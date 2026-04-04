export type AccountType = "individual" | "legal_entity";

export interface User {
  id: number;
  email: string;
  account_type: AccountType;
  first_name: string | null;
  last_name: string | null;
  patronymic: string | null;
  phone: string | null;
  company_name: string | null;
  inn: string | null;
  ogrn: string | null;
  kpp: string | null;
  legal_address: string | null;
  contact_person: string | null;
  position: string | null;
  is_email_verified: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface RegisterIndividualData {
  email: string;
  password: string;
  first_name: string;
  last_name: string;
  patronymic?: string;
  phone?: string;
}

export interface RegisterLegalEntityData {
  email: string;
  password: string;
  company_name: string;
  inn: string;
  ogrn?: string;
  kpp?: string;
  legal_address?: string;
  contact_person: string;
  position?: string;
  phone?: string;
}

export interface LoginData {
  email: string;
  password: string;
}

export interface UpdateProfileData {
  first_name?: string;
  last_name?: string;
  patronymic?: string;
  phone?: string;
  company_name?: string;
  inn?: string;
  ogrn?: string;
  kpp?: string;
  legal_address?: string;
  contact_person?: string;
  position?: string;
}
