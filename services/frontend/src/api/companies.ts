import api from "./client";

export interface Company {
  id: number;
  inn: string;
  name: string;
  is_active: boolean;
  created_at: string;
}

export interface AddCompanyData {
  inn: string;
  name: string;
}

export interface BulkImportSkipped {
  row: number;
  inn: string;
  name: string;
  reason: string;
}

export interface BulkImportError {
  row: number;
  inn: string | null;
  name: string | null;
  reason: string;
}

export interface BulkImportResult {
  added: Company[];
  skipped: BulkImportSkipped[];
  errors: BulkImportError[];
}

export const companiesApi = {
  list: () => api.get<Company[]>("/companies"),
  add: (data: AddCompanyData) => api.post<Company>("/companies", data),
  remove: (id: number) => api.delete<{ message: string }>(`/companies/${id}`),
  bulkImport: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return api.post<BulkImportResult>("/companies/bulk-import", form, {
      headers: { "Content-Type": "multipart/form-data" },
    });
  },
};
