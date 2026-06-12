import { NextRequest } from "next/server";

import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { requireAuth, requireAdmin } from "@/lib/auth/require-auth";
import {
  ALLOWED_IMAGE_EXTENSIONS,
  ALLOWED_IMAGE_TYPES,
  MAX_IMAGE_SIZE_BYTES,
} from "@/lib/dataset-constants";
import { createDatasetFieldsSchema } from "@/lib/validations/dataset.schema";
import {
  createDataset,
  getDatasets,
  getUserDatasets,
} from "@/services/dataset.service";

export async function GET(request: NextRequest) {
  try {
    const user = await requireAuth();
    const scope = request.nextUrl.searchParams.get("scope");

    if (scope === "all") {
      await requireAdmin();
      const datasets = await getDatasets();
      return apiSuccess({ datasets });
    }

    const datasets = await getUserDatasets(user.id);
    return apiSuccess({ datasets });
  } catch (error) {
    return handleApiError(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    const user = await requireAuth();
    const formData = await request.formData();

    const hindiTranslation = String(formData.get("hindiTranslation") ?? "");
    const kaithiTextRaw = formData.get("kaithiText");
    const kaithiText =
      typeof kaithiTextRaw === "string" && kaithiTextRaw.trim()
        ? kaithiTextRaw.trim()
        : undefined;

    const parsed = createDatasetFieldsSchema.safeParse({
      hindiTranslation,
      kaithiText,
    });

    if (!parsed.success) {
      return apiError(parsed.error.issues[0]?.message ?? "Invalid dataset data.");
    }

    const imageFile = formData.get("kaithiImage");
    let imagePayload:
      | { buffer: Buffer; originalName: string; mimeType: string }
      | undefined;

    if (imageFile instanceof File && imageFile.size > 0) {
      const ext = `.${imageFile.name.split(".").pop()?.toLowerCase() ?? ""}`;

      if (
        !ALLOWED_IMAGE_TYPES.includes(
          imageFile.type as (typeof ALLOWED_IMAGE_TYPES)[number],
        ) &&
        !ALLOWED_IMAGE_EXTENSIONS.includes(ext)
      ) {
        return apiError("Unsupported image format. Use JPG, JPEG, PNG, or WEBP.");
      }

      if (imageFile.size > MAX_IMAGE_SIZE_BYTES) {
        return apiError("Image must be smaller than 5 MB.");
      }

      const buffer = Buffer.from(await imageFile.arrayBuffer());
      imagePayload = {
        buffer,
        originalName: imageFile.name,
        mimeType: imageFile.type || "application/octet-stream",
      };
    }

    if (!imagePayload && !parsed.data.kaithiText) {
      return apiError("Upload at least a Kaithi image or text content.");
    }

    const dataset = await createDataset({
      userId: user.id,
      hindiTranslation: parsed.data.hindiTranslation,
      kaithiText: parsed.data.kaithiText,
      imageFile: imagePayload,
    });

    return apiSuccess({ dataset }, 201);
  } catch (error) {
    return handleApiError(error);
  }
}
