import { z } from "zod";

export const loginSchema = z.object({
  email: z.string().email("Enter a valid email address"),
  password: z.string().min(6, "Password must be at least 6 characters"),
});

export const signupSchema = z.object({
  name: z.string().trim().min(2, "Name must be at least 2 characters"),
  email: z.string().email("Enter a valid email address"),
  password: z.string().min(6, "Password must be at least 6 characters"),
});

export const updateDatasetSchema = z.object({
  hindiTranslation: z.string().trim().min(1).max(2000).optional(),
  status: z.enum(["pending", "approved", "rejected"]).optional(),
});

export const bulkDatasetSchema = z.object({
  ids: z.array(z.string().min(1)).min(1),
  action: z.enum(["approve", "reject", "delete"]),
});

export const createDatasetFieldsSchema = z.object({
  hindiTranslation: z.string().trim().min(1).max(2000),
  kaithiText: z.string().optional(),
});
