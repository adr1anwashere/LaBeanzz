import { apiFetch } from "./client";

/** What owners see: public profile fields only (blueprint section C). */
export interface Supplier {
  id: string;
  business_name: string;
  description: string | null;
  location: string | null;
  region: string | null;
  country: string | null;
  story: string | null;
  photo_url: string | null;
  created_at: string;
}

export interface SuppliersResponse {
  items: Supplier[];
}

/** The signed-in supplier's own profile, including contact details. */
export interface OwnSupplierProfile {
  id: string;
  user_id: string;
  company_name: string;
  description: string | null;
  location: string | null;
  region: string | null;
  country: string | null;
  story: string | null;
  photo_url: string | null;
  contact_email: string | null;
  website: string | null;
  created_at: string;
}

export type SupplierProfilePatch = Partial<
  Pick<
    OwnSupplierProfile,
    | "company_name"
    | "description"
    | "location"
    | "region"
    | "country"
    | "story"
    | "photo_url"
    | "contact_email"
    | "website"
  >
>;

export function getSuppliers(): Promise<SuppliersResponse> {
  return apiFetch<SuppliersResponse>("suppliers");
}

export function getSupplier(id: string): Promise<Supplier> {
  return apiFetch<Supplier>(`suppliers/${id}`);
}

export function getOwnSupplierProfile(): Promise<OwnSupplierProfile> {
  return apiFetch<OwnSupplierProfile>("supplier/profile");
}

export function updateOwnSupplierProfile(patch: SupplierProfilePatch): Promise<OwnSupplierProfile> {
  return apiFetch<OwnSupplierProfile>("supplier/profile", { method: "PATCH", body: patch });
}
