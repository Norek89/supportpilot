export type UserRole = "company_admin" | "operator";

export interface Company {
  id: string;
  name: string;
  slug: string;
  default_locale: "de" | "en";
}

export interface User {
  id: string;
  email: string;
  full_name: string | null;
  role: UserRole;
  is_active: boolean;
  is_email_verified: boolean;
}

export interface Me extends User {
  company: Company;
}

export interface PlatformAdmin {
  id: string;
  email: string;
  full_name: string | null;
}
