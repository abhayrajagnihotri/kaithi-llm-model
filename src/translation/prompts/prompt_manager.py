"""Centralised prompt management for the Kaithi-to-Hindi translation pipeline.

All prompt templates live here.  The inference pipeline (``LlamaTranslator``)
imports :class:`PromptManager` and calls :meth:`PromptManager.render` — it
never builds prompt strings itself.  Changing, versioning, or A/B-testing
prompts requires edits only in this file.

Supported template strategies
------------------------------
* ``zero_shot``        — bare instruction, no examples.
* ``instruction``      — structured instruction / input / response format
                         suited to instruction-tuned Llama checkpoints.
* ``few_shot``         — instruction followed by worked examples before the
                         live input (examples supplied at render time).
* ``fine_tuned``       — minimal wrapper for a model that was fine-tuned on
                         Kaithi↔Hindi pairs and needs no scaffolding.

Adding a new strategy requires only:

1. Add a member to :class:`PromptStrategy`.
2. Add its raw template string to :data:`_TEMPLATES`.
3. If it needs custom render logic, override in ``_render_*`` — otherwise the
   default ``str.format_map`` path handles it automatically.
"""

import logging
from dataclasses import dataclass, field
from enum import Enum
from string import Formatter
from typing import Any

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Strategy enum
# ---------------------------------------------------------------------------


class PromptStrategy(str, Enum):
    """Enumeration of available prompt strategies.

    Adding a future strategy means adding one entry here and one template
    string in :data:`_TEMPLATES`.  Nothing else in the pipeline changes.
    """

    ZERO_SHOT = "zero_shot"
    INSTRUCTION = "instruction"
    FEW_SHOT = "few_shot"
    FINE_TUNED = "fine_tuned"


# ---------------------------------------------------------------------------
# Raw template registry
# ---------------------------------------------------------------------------

_TEMPLATES: dict[PromptStrategy, str] = {
    # ------------------------------------------------------------------
    # Zero-shot — minimal instruction, no framing.
    # Suited for base (non-instruction-tuned) checkpoints.
    # ------------------------------------------------------------------
    PromptStrategy.ZERO_SHOT: (
        "Translate the following Kaithi text into Hindi.\n\n"
        "Kaithi:\n{input_text}\n\n"
        "Hindi:\n"
    ),

    # ------------------------------------------------------------------
    # Instruction — structured ### blocks expected by Llama-instruct /
    # Alpaca-style fine-tunes.
    # ------------------------------------------------------------------
    PromptStrategy.INSTRUCTION: (
        "### Instruction:\n"
        "Translate the following Kaithi script text into Hindi. "
        "Return only the Hindi translation — no explanations.\n\n"
        "### Input:\n"
        "{input_text}\n\n"
        "### Response:\n"
    ),

    # ------------------------------------------------------------------
    # Few-shot — examples block injected between the instruction and the
    # live input.  Callers supply ``examples`` as a list of
    # ``{"kaithi": ..., "hindi": ...}`` dicts at render time.
    # The ``{examples_block}`` placeholder is populated automatically by
    # :meth:`PromptManager._render_few_shot`.
    # ------------------------------------------------------------------
    PromptStrategy.FEW_SHOT: (
        "Translate Kaithi script text into Hindi.\n\n"
        "Here are some examples:\n\n"
        "{examples_block}"
        "Now translate the following:\n\n"
        "Kaithi:\n{input_text}\n\n"
        "Hindi:\n"
    ),

    # ------------------------------------------------------------------
    # Fine-tuned — bare separator format for a model trained directly on
    # Kaithi↔Hindi pairs with no instruction scaffolding.
    # ------------------------------------------------------------------
    PromptStrategy.FINE_TUNED: (
        "<s>[KAITHI] {input_text} [HINDI] "
    ),
}

# Single example block used inside FEW_SHOT templates.
_FEW_SHOT_EXAMPLE_TEMPLATE: str = (
    "Kaithi:\n{kaithi}\n"
    "Hindi:\n{hindi}\n\n"
)


# ---------------------------------------------------------------------------
# Prompt metadata
# ---------------------------------------------------------------------------


@dataclass
class PromptTemplate:
    """Stores a raw template alongside descriptive metadata.

    Attributes:
        strategy: The :class:`PromptStrategy` this template belongs to.
        template: Raw template string with ``{placeholder}`` slots.
        description: Human-readable explanation of when to use this template.
        version: Semantic version string for prompt experiment tracking.
        required_vars: Variable names that *must* be supplied to
            :meth:`PromptManager.render`.  Populated automatically from the
            template if left empty.
        optional_vars: Variable names that may be omitted (they have defaults
            or are filled in by the render layer).
        metadata: Free-form key/value store for experiment tags, author,
            date, etc.
    """

    strategy: PromptStrategy
    template: str
    description: str = ""
    version: str = "1.0.0"
    required_vars: list[str] = field(default_factory=list)
    optional_vars: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.required_vars:
            self.required_vars = _extract_placeholders(self.template)


# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------


def _extract_placeholders(template: str) -> list[str]:
    """Return the unique placeholder names present in *template*.

    Uses :class:`string.Formatter` so it handles nested/complex format specs
    correctly without a regex.

    Args:
        template: A ``str.format``-style template string.

    Returns:
        Deduplicated list of field names in declaration order.
    """
    seen: set[str] = set()
    names: list[str] = []
    for _, field_name, _, _ in Formatter().parse(template):
        if field_name and field_name not in seen:
            seen.add(field_name)
            names.append(field_name)
    return names


# ---------------------------------------------------------------------------
# Prompt manager
# ---------------------------------------------------------------------------


class PromptManager:
    """Central registry and renderer for all translation prompt templates.

    A single :class:`PromptManager` instance is meant to be created once
    (e.g. at application startup) and shared across inference calls.

    Usage::

        manager = PromptManager()

        # Simple zero-shot render
        prompt = manager.render("𑂍𑂶𑂟𑂲 𑂧𑂶𑂩𑂅𑂶")

        # Instruction-style prompt
        prompt = manager.render(
            "𑂍𑂶𑂟𑂲 𑂧𑂶𑂩𑂅𑂶",
            strategy=PromptStrategy.INSTRUCTION,
        )

        # Few-shot with examples
        prompt = manager.render(
            "𑂍𑂶𑂟𑂲 𑂧𑂶𑂩𑂅𑂶",
            strategy=PromptStrategy.FEW_SHOT,
            examples=[
                {"kaithi": "𑂍𑂶𑂟𑂲", "hindi": "कैथी"},
            ],
        )
    """

    def __init__(
        self,
        default_strategy: PromptStrategy = PromptStrategy.ZERO_SHOT,
    ) -> None:
        """Populate the internal template registry and set the default strategy.

        Args:
            default_strategy: Strategy used by :meth:`render` when the caller
                does not specify one explicitly.
        """
        self._default_strategy = default_strategy
        self._registry: dict[PromptStrategy, PromptTemplate] = {}
        self._register_builtin_templates()

        logger.debug(
            "PromptManager initialised (default_strategy='%s', templates=%d)",
            self._default_strategy.value,
            len(self._registry),
        )

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def _register_builtin_templates(self) -> None:
        """Populate the registry with all entries from :data:`_TEMPLATES`."""
        descriptions: dict[PromptStrategy, str] = {
            PromptStrategy.ZERO_SHOT: (
                "Minimal instruction with no examples. "
                "Best for base (non-instruction-tuned) checkpoints."
            ),
            PromptStrategy.INSTRUCTION: (
                "Structured ### blocks for Llama-instruct / Alpaca-style models."
            ),
            PromptStrategy.FEW_SHOT: (
                "Includes worked examples before the live input. "
                "Pass examples=[{kaithi:..., hindi:...}] to render()."
            ),
            PromptStrategy.FINE_TUNED: (
                "Bare separator format for models fine-tuned on Kaithi↔Hindi pairs."
            ),
        }
        for strategy, template_str in _TEMPLATES.items():
            self.register_template(
                PromptTemplate(
                    strategy=strategy,
                    template=template_str,
                    description=descriptions.get(strategy, ""),
                )
            )

    def register_template(self, prompt_template: PromptTemplate) -> None:
        """Add or replace a template in the registry.

        Allows callers to inject custom or experimental templates at runtime
        without modifying this file.

        Args:
            prompt_template: The :class:`PromptTemplate` to register.

        Raises:
            TypeError: If *prompt_template* is not a :class:`PromptTemplate`.
        """
        if not isinstance(prompt_template, PromptTemplate):
            raise TypeError(
                f"Expected PromptTemplate, got {type(prompt_template).__name__!r}."
            )
        self._registry[prompt_template.strategy] = prompt_template
        logger.debug(
            "Registered template for strategy='%s' (version=%s)",
            prompt_template.strategy.value,
            prompt_template.version,
        )

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def render(
        self,
        input_text: str,
        strategy: PromptStrategy | None = None,
        **kwargs: Any,
    ) -> str:
        """Render a prompt template with the supplied input text.

        Args:
            input_text: Raw Kaithi source text to embed in the prompt.
            strategy: Which template to use.  Falls back to
                :attr:`_default_strategy` when ``None``.
            **kwargs: Extra variables forwarded to the template renderer.
                For the ``few_shot`` strategy, pass
                ``examples=[{"kaithi": ..., "hindi": ...}, ...]``.

        Returns:
            Fully rendered prompt string ready to pass to the model.

        Raises:
            ValueError: If *input_text* is empty, or a required template
                variable is missing from *kwargs*.
            KeyError: If the requested strategy has no registered template.
        """
        input_text = input_text.strip()
        if not input_text:
            raise ValueError("input_text must not be empty or whitespace-only.")

        active_strategy = strategy or self._default_strategy
        template = self._get_template(active_strategy)

        logger.debug(
            "render() called (strategy='%s', input_chars=%d)",
            active_strategy.value,
            len(input_text),
        )

        prompt = self._dispatch_render(template, input_text, **kwargs)

        logger.debug(
            "render() complete (strategy='%s', prompt_chars=%d)",
            active_strategy.value,
            len(prompt),
        )
        return prompt

    def _dispatch_render(
        self,
        template: PromptTemplate,
        input_text: str,
        **kwargs: Any,
    ) -> str:
        """Route rendering to the correct strategy-specific method.

        Args:
            template: Resolved :class:`PromptTemplate`.
            input_text: Validated source text.
            **kwargs: Strategy-specific extra variables.

        Returns:
            Rendered prompt string.
        """
        strategy = template.strategy

        if strategy is PromptStrategy.FEW_SHOT:
            return self._render_few_shot(template, input_text, **kwargs)

        # All other strategies use generic variable substitution.
        return self._render_generic(template, input_text, **kwargs)

    def _render_generic(
        self,
        template: PromptTemplate,
        input_text: str,
        **kwargs: Any,
    ) -> str:
        """Render any template that only requires ``{input_text}`` substitution.

        Args:
            template: The :class:`PromptTemplate` to render.
            input_text: Validated source text.
            **kwargs: Additional variables forwarded to ``str.format_map``.

        Returns:
            Rendered prompt string.

        Raises:
            ValueError: If a required variable is absent from *kwargs*.
        """
        variables: dict[str, Any] = {"input_text": input_text, **kwargs}
        missing = [
            v for v in template.required_vars
            if v not in variables and v not in template.optional_vars
        ]
        if missing:
            raise ValueError(
                f"Missing required template variable(s) for strategy "
                f"'{template.strategy.value}': {missing}."
            )
        try:
            return template.template.format_map(variables)
        except KeyError as exc:
            raise ValueError(
                f"Template rendering failed for strategy "
                f"'{template.strategy.value}': missing key {exc}."
            ) from exc

    def _render_few_shot(
        self,
        template: PromptTemplate,
        input_text: str,
        examples: list[dict[str, str]] | None = None,
        **kwargs: Any,
    ) -> str:
        """Render the few-shot template with an optional examples block.

        Each entry in *examples* must have ``"kaithi"`` and ``"hindi"`` keys.
        When *examples* is empty or ``None``, the examples block is omitted
        and the template degrades gracefully to a zero-shot style.

        Args:
            template: The few-shot :class:`PromptTemplate`.
            input_text: Validated Kaithi source text.
            examples: List of ``{"kaithi": ..., "hindi": ...}`` dicts.
            **kwargs: Additional variables forwarded to ``str.format_map``.

        Returns:
            Rendered few-shot prompt string.

        Raises:
            ValueError: If any example dict is missing required keys.
        """
        examples_block = ""
        if examples:
            parts: list[str] = []
            for idx, ex in enumerate(examples):
                if "kaithi" not in ex or "hindi" not in ex:
                    raise ValueError(
                        f"Example at index {idx} must have 'kaithi' and "
                        f"'hindi' keys, got: {list(ex.keys())}."
                    )
                parts.append(
                    _FEW_SHOT_EXAMPLE_TEMPLATE.format(
                        kaithi=ex["kaithi"], hindi=ex["hindi"]
                    )
                )
            examples_block = "".join(parts)
            logger.debug("Few-shot examples block built (%d examples)", len(examples))

        variables: dict[str, Any] = {
            "input_text": input_text,
            "examples_block": examples_block,
            **kwargs,
        }
        return template.template.format_map(variables)

    # ------------------------------------------------------------------
    # Introspection helpers
    # ------------------------------------------------------------------

    def _get_template(self, strategy: PromptStrategy) -> PromptTemplate:
        """Retrieve a registered template or raise a descriptive error.

        Args:
            strategy: The :class:`PromptStrategy` to look up.

        Returns:
            The corresponding :class:`PromptTemplate`.

        Raises:
            KeyError: If no template is registered for *strategy*.
        """
        if strategy not in self._registry:
            raise KeyError(
                f"No template registered for strategy '{strategy.value}'. "
                f"Available: {[s.value for s in self._registry]}."
            )
        return self._registry[strategy]

    def list_strategies(self) -> list[str]:
        """Return the strategy names of all registered templates.

        Returns:
            List of strategy value strings (e.g. ``["zero_shot", ...]``).
        """
        return [s.value for s in self._registry]

    def get_template_info(self, strategy: PromptStrategy) -> dict[str, Any]:
        """Return metadata for a registered template without rendering it.

        Args:
            strategy: The strategy to inspect.

        Returns:
            Dict with keys: ``strategy``, ``version``, ``description``,
            ``required_vars``, ``optional_vars``, ``metadata``.

        Raises:
            KeyError: If *strategy* is not registered.
        """
        tmpl = self._get_template(strategy)
        return {
            "strategy": tmpl.strategy.value,
            "version": tmpl.version,
            "description": tmpl.description,
            "required_vars": tmpl.required_vars,
            "optional_vars": tmpl.optional_vars,
            "metadata": tmpl.metadata,
        }

    @property
    def default_strategy(self) -> PromptStrategy:
        """The strategy used by :meth:`render` when none is specified."""
        return self._default_strategy

    @default_strategy.setter
    def default_strategy(self, strategy: PromptStrategy) -> None:
        if strategy not in self._registry:
            raise KeyError(
                f"Cannot set default to unregistered strategy '{strategy.value}'."
            )
        self._default_strategy = strategy
        logger.debug("Default strategy changed to '%s'", strategy.value)

    def __repr__(self) -> str:
        return (
            f"PromptManager("
            f"default='{self._default_strategy.value}', "
            f"strategies={self.list_strategies()})"
        )
