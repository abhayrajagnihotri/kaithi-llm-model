"use client";

import { useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Textarea } from "@/components/ui/textarea";
import {
  CLOUD_PROVIDER_FORMS,
  CREDENTIAL_PROVIDER_OPTIONS,
  isSecretProviderField,
  type CredentialProviderName,
  type ProviderFieldDef,
} from "@/lib/cloud-provider-forms";
import { saveCloudProviderCredentials } from "@/lib/api/cloud-gpu-client";
import type { CloudProvider } from "@/types/cloud-gpu";

type Props = {
  cloudProviders: CloudProvider[];
  onSaved: () => Promise<void>;
};

function secretPlaceholder(configured: boolean): string {
  return configured ? "Leave blank to keep existing" : "";
}

function ProviderField({
  field,
  configured,
  value,
  onChange,
}: {
  field: ProviderFieldDef;
  configured: boolean;
  value: string;
  onChange: (value: string) => void;
}) {
  const isSecret = isSecretProviderField(field.key);
  const placeholder =
    field.placeholder ?? (isSecret ? secretPlaceholder(configured) : undefined);

  if (field.kind === "textarea") {
    return (
      <div className="space-y-1.5 sm:col-span-2">
        <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">
          {field.label}
          {field.required ? " *" : ""}
        </label>
        <Textarea
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          className="font-mono text-xs"
          rows={5}
        />
        {field.hint ? (
          <p className="text-xs text-slate-500 dark:text-slate-400">{field.hint}</p>
        ) : null}
      </div>
    );
  }

  return (
    <div>
      <Input
        label={`${field.label}${field.required ? " *" : ""}`}
        type={field.kind === "password" ? "password" : "text"}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
      />
      {field.hint ? (
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{field.hint}</p>
      ) : null}
    </div>
  );
}

export function CloudProviderCredentialsForm({ cloudProviders, onSaved }: Props) {
  const [provider, setProvider] = useState<CredentialProviderName>("aws");
  const [values, setValues] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const formDef = CLOUD_PROVIDER_FORMS[provider];
  const providerRecord = useMemo(
    () => cloudProviders.find((item) => item.providerName === provider),
    [cloudProviders, provider],
  );
  const configured = providerRecord?.configured ?? false;

  useEffect(() => {
    const fields = CLOUD_PROVIDER_FORMS[provider].fields;
    const next: Record<string, string> = {};
    for (const field of fields) {
      if (field.scope === "configuration") {
        next[field.key] = providerRecord?.configuration[field.key] ?? "";
      }
    }
    setValues(next);
    setError(null);
  }, [provider, providerRecord]);

  const setField = (key: string, value: string) => {
    setValues((current) => ({ ...current, [key]: value }));
  };

  const handleSave = async () => {
    setError(null);
    const credentials: Record<string, string> = {};
    const configuration: Record<string, string> = {};

    for (const field of formDef.fields) {
      const value = (values[field.key] ?? "").trim();
      const isSecret = isSecretProviderField(field.key);
      const missingRequired =
        field.required && !value && !(configured && isSecret);

      if (missingRequired) {
        setError(`${field.label} is required.`);
        return;
      }

      if (!value) continue;
      if (field.scope === "credentials") {
        credentials[field.key] = value;
      } else {
        configuration[field.key] = value;
      }
    }

    setSaving(true);
    try {
      await saveCloudProviderCredentials({
        providerName: provider,
        credentials,
        configuration,
      });
      setValues((current) => {
        const cleared = { ...current };
        for (const field of formDef.fields) {
          if (isSecretProviderField(field.key)) {
            cleared[field.key] = "";
          }
        }
        return cleared;
      });
      await onSaved();
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Save failed.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-4 rounded-lg border border-slate-200 p-4 dark:border-slate-700">
      <div className="space-y-1.5">
        <label className="block text-sm font-medium">Provider</label>
        <select
          value={provider}
          onChange={(e) => setProvider(e.target.value as CredentialProviderName)}
          className="block w-full max-w-xs rounded-lg border border-slate-300 bg-white/80 px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-800/80"
        >
          {CREDENTIAL_PROVIDER_OPTIONS.map((name) => (
            <option key={name} value={name}>
              {CLOUD_PROVIDER_FORMS[name].label}
            </option>
          ))}
        </select>
      </div>

      <p className="text-sm text-slate-600 dark:text-slate-400">
        Fill all fields below and save. Secrets are encrypted at rest.
        {configured ? " Leave secret fields blank to keep existing values." : null}
      </p>

      <div className="grid gap-4 sm:grid-cols-2">
        {formDef.fields.map((field) => (
          <ProviderField
            key={field.key}
            field={field}
            configured={configured}
            value={values[field.key] ?? ""}
            onChange={(value) => setField(field.key, value)}
          />
        ))}
      </div>

      {error ? <p className="text-sm text-red-600 dark:text-red-400">{error}</p> : null}

      <Button loading={saving} onClick={() => void handleSave()}>
        Save {formDef.label} Credentials
      </Button>
    </div>
  );
}
