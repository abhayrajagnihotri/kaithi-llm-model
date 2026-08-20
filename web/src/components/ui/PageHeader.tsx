import { cn } from "@/lib/utils";

interface PageHeaderProps {
  title: string;
  description?: string;
  className?: string;
}

export function PageHeader({ title, description, className }: PageHeaderProps) {
  return (
    <div className={cn("mb-8 animate-fade-in-up", className)}>
      <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-3xl">
        {title.split(" ").length > 1 ? (
          <>
            {title.split(" ").slice(0, -1).join(" ")}{" "}
            <span className="gradient-text">{title.split(" ").slice(-1)[0]}</span>
          </>
        ) : (
          <span className="gradient-text">{title}</span>
        )}
      </h1>
      {description ? (
        <p className="mt-2 max-w-2xl text-slate-600 dark:text-slate-400">{description}</p>
      ) : null}
    </div>
  );
}
