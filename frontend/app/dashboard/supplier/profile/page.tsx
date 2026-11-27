"use client";

import { useEffect, useState, useTransition } from "react";
import { ApiError } from "@/lib/api/client";
import {
  getOwnSupplierProfile,
  updateOwnSupplierProfile,
  type OwnSupplierProfile,
  type SupplierProfilePatch,
} from "@/lib/api/suppliers";
import { SupplierPhoto } from "@/components/ui/SupplierPhoto";

type FieldName = keyof SupplierProfilePatch;

interface FieldSpec {
  name: FieldName;
  label: string;
  hint?: string;
  type?: "text" | "email" | "url" | "textarea";
  maxLength: number;
  required?: boolean;
}

const PUBLIC_FIELDS: FieldSpec[] = [
  { name: "company_name", label: "Business name", maxLength: 200, required: true },
  { name: "description", label: "Short description", hint: "One or two sentences shown in the supplier directory.", type: "textarea", maxLength: 2000 },
  { name: "story", label: "Your story", hint: "Where you source from and how you work. Shown on your public profile.", type: "textarea", maxLength: 4000 },
  { name: "location", label: "Location", hint: "e.g. Pitalito, Huila", maxLength: 200 },
  { name: "region", label: "Region", maxLength: 100 },
  { name: "country", label: "Country", maxLength: 100 },
  { name: "photo_url", label: "Photo URL", hint: "A link to an image you host. Must start with https://", type: "url", maxLength: 500 },
];

const PRIVATE_FIELDS: FieldSpec[] = [
  { name: "contact_email", label: "Contact email", type: "email", maxLength: 254 },
  { name: "website", label: "Website", type: "url", maxLength: 500 },
];

const ALL_FIELDS = [...PUBLIC_FIELDS, ...PRIVATE_FIELDS];

type Values = Record<FieldName, string>;

function toValues(profile: OwnSupplierProfile): Values {
  return Object.fromEntries(ALL_FIELDS.map((f) => [f.name, profile[f.name] ?? ""])) as Values;
}

const inputClass =
  "w-full rounded-lg border border-border bg-surface-2 px-3 py-2 text-sm text-text placeholder:text-text-3 focus:outline-none focus:ring-2 focus:ring-brand-500";

export default function SupplierProfilePage() {
  const [saved, setSaved] = useState<Values | null>(null);
  const [values, setValues] = useState<Values | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<Partial<Record<FieldName, string>>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [isPending, startTransition] = useTransition();

  useEffect(() => {
    let cancelled = false;
    getOwnSupplierProfile()
      .then((profile) => {
        if (cancelled) return;
        const v = toValues(profile);
        setSaved(v);
        setValues(v);
      })
      .catch(() => {
        if (!cancelled) setLoadFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (loadFailed) {
    return (
      <div className="rounded-xl border border-danger/30 bg-danger/5 p-4 text-sm text-danger">
        Your profile could not be loaded. Refresh the page to try again.
      </div>
    );
  }
  if (!values || !saved) return <div className="py-16 text-center text-sm text-text-3">Loading…</div>;

  const changed = ALL_FIELDS.filter((f) => values[f.name].trim() !== saved[f.name].trim());

  function set(name: FieldName, value: string) {
    setValues((prev) => (prev ? { ...prev, [name]: value } : prev));
    setFieldErrors((prev) => ({ ...prev, [name]: undefined }));
    setNotice(null);
  }

  function save(e: React.FormEvent) {
    e.preventDefault();
    if (!values || changed.length === 0) return;
    setFormError(null);
    setNotice(null);

    // Only send what changed; an emptied field is sent as "" so the API clears it
    const patch: SupplierProfilePatch = Object.fromEntries(
      changed.map((f) => [f.name, values[f.name].trim()])
    );

    startTransition(async () => {
      try {
        const updated = await updateOwnSupplierProfile(patch);
        const v = toValues(updated);
        setSaved(v);
        setValues(v);
        setFieldErrors({});
        setNotice("Profile saved. Owners see the public fields straight away.");
      } catch (err) {
        if (err instanceof ApiError && err.status === 422) {
          const body = err.body as { fields?: Record<string, string> };
          const next: Partial<Record<FieldName, string>> = {};
          for (const [key, msg] of Object.entries(body.fields ?? {})) {
            const name = key.split(".")[0] as FieldName;
            next[name] = msg.replace(/^Value error, /, "");
          }
          setFieldErrors(next);
          setFormError("Some fields need attention.");
        } else {
          setFormError("Your changes could not be saved. Please try again.");
        }
      }
    });
  }

  function renderField(f: FieldSpec) {
    const id = `field-${f.name}`;
    const error = fieldErrors[f.name];
    const common = {
      id,
      value: values![f.name],
      maxLength: f.maxLength,
      required: f.required,
      "aria-invalid": Boolean(error),
      "aria-describedby": error || f.hint ? `${id}-help` : undefined,
      onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => set(f.name, e.target.value),
      className: `${inputClass} ${error ? "border-danger" : ""}`,
    };
    return (
      <div key={f.name} className="flex flex-col gap-1.5">
        <label htmlFor={id} className="text-sm font-medium text-text">
          {f.label}
          {f.required && <span className="ml-1 text-xs text-danger">*</span>}
        </label>
        {f.type === "textarea" ? (
          <textarea {...common} rows={f.name === "story" ? 5 : 2} className={`${common.className} resize-y`} />
        ) : (
          <input {...common} type={f.type ?? "text"} />
        )}
        {(error || f.hint) && (
          <p id={`${id}-help`} className={`text-xs ${error ? "text-danger" : "text-text-3"}`}>
            {error ?? f.hint}
          </p>
        )}
      </div>
    );
  }

  return (
    <form onSubmit={save} className="mx-auto flex max-w-2xl flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold text-text">Your Profile</h1>
        <p className="mt-1 text-sm text-text-3">
          Owners see your public profile in the supplier directory and next to your beans.
        </p>
      </div>

      <section className="flex flex-col gap-4 rounded-xl border border-border bg-surface p-5 sm:p-6">
        <h2 className="text-base font-semibold text-text">Public profile</h2>
        {PUBLIC_FIELDS.map(renderField)}
        {values.photo_url.trim().startsWith("https://") && (
          <div>
            <p className="mb-2 text-xs text-text-3">Preview</p>
            <SupplierPhoto src={values.photo_url.trim()} alt={values.company_name} className="h-40 w-full sm:w-72" />
          </div>
        )}
      </section>

      <section className="flex flex-col gap-4 rounded-xl border border-border bg-surface p-5 sm:p-6">
        <div>
          <h2 className="text-base font-semibold text-text">Contact details</h2>
          <p className="mt-1 text-xs text-text-3">Private. Owners do not see these.</p>
        </div>
        {PRIVATE_FIELDS.map(renderField)}
      </section>

      {formError && (
        <p role="alert" className="rounded-lg border border-danger/30 bg-danger/5 px-3 py-2 text-sm text-danger">
          {formError}
        </p>
      )}
      {notice && (
        <p role="status" className="rounded-lg border border-success/30 bg-success/10 px-3 py-2 text-sm text-success">
          {notice}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <button
          type="submit"
          disabled={changed.length === 0 || isPending}
          className="rounded-lg bg-brand-500 px-5 py-2.5 text-sm font-semibold text-on-accent hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
        >
          {isPending ? "Saving…" : "Save changes"}
        </button>
        {changed.length > 0 && !isPending && (
          <button
            type="button"
            onClick={() => {
              setValues(saved);
              setFieldErrors({});
              setFormError(null);
            }}
            className="rounded-lg border border-border px-4 py-2.5 text-sm text-text-2 hover:bg-surface"
          >
            Discard changes
          </button>
        )}
      </div>
    </form>
  );
}
