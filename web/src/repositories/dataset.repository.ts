import type { DatasetStatus, Prisma } from "@prisma/client";

import { prisma } from "@/lib/prisma";

export type DatasetWithUser = Prisma.DatasetEntryGetPayload<{
  include: { user: { select: { id: true; name: true; email: true; role: true } } };
}>;

const userSelect = {
  id: true,
  name: true,
  email: true,
  role: true,
} as const;

export async function createDatasetEntry(data: {
  userId: string;
  kaithiImagePath?: string | null;
  kaithiText?: string | null;
  hindiTranslation: string;
}): Promise<DatasetWithUser> {
  return prisma.datasetEntry.create({
    data: {
      userId: data.userId,
      kaithiImagePath: data.kaithiImagePath ?? null,
      kaithiText: data.kaithiText ?? null,
      hindiTranslation: data.hindiTranslation,
      status: "pending",
    },
    include: { user: { select: userSelect } },
  });
}

export async function findAllDatasets(): Promise<DatasetWithUser[]> {
  return prisma.datasetEntry.findMany({
    include: { user: { select: userSelect } },
    orderBy: { createdAt: "desc" },
  });
}

export async function findDatasetsByUserId(
  userId: string,
): Promise<DatasetWithUser[]> {
  return prisma.datasetEntry.findMany({
    where: { userId },
    include: { user: { select: userSelect } },
    orderBy: { createdAt: "desc" },
  });
}

export async function findDatasetById(
  id: string,
): Promise<DatasetWithUser | null> {
  return prisma.datasetEntry.findUnique({
    where: { id },
    include: { user: { select: userSelect } },
  });
}

export async function updateDatasetEntry(
  id: string,
  data: {
    hindiTranslation?: string;
    status?: DatasetStatus;
    kaithiText?: string | null;
    kaithiImagePath?: string | null;
  },
): Promise<DatasetWithUser | null> {
  try {
    return await prisma.datasetEntry.update({
      where: { id },
      data,
      include: { user: { select: userSelect } },
    });
  } catch {
    return null;
  }
}

export async function deleteDatasetEntry(id: string): Promise<DatasetWithUser | null> {
  try {
    return await prisma.datasetEntry.delete({
      where: { id },
      include: { user: { select: userSelect } },
    });
  } catch {
    return null;
  }
}

export async function bulkUpdateDatasetStatus(
  ids: string[],
  status: DatasetStatus,
): Promise<number> {
  const result = await prisma.datasetEntry.updateMany({
    where: { id: { in: ids } },
    data: { status },
  });
  return result.count;
}

export async function bulkDeleteDatasetEntries(ids: string[]): Promise<number> {
  const result = await prisma.datasetEntry.deleteMany({
    where: { id: { in: ids } },
  });
  return result.count;
}

export async function getDatasetStats(userId?: string) {
  const where = userId ? { userId } : undefined;

  const [total, pending, approved, rejected] = await Promise.all([
    prisma.datasetEntry.count({ where }),
    prisma.datasetEntry.count({ where: { ...where, status: "pending" } }),
    prisma.datasetEntry.count({ where: { ...where, status: "approved" } }),
    prisma.datasetEntry.count({ where: { ...where, status: "rejected" } }),
  ]);

  return { total, pending, approved, rejected };
}

export async function findDatasetsByIds(ids: string[]): Promise<DatasetWithUser[]> {
  if (ids.length === 0) {
    return [];
  }

  return prisma.datasetEntry.findMany({
    where: { id: { in: ids } },
    include: { user: { select: userSelect } },
  });
}

export async function findApprovedDatasets(): Promise<
  { kaithiImagePath: string | null; hindiTranslation: string }[]
> {
  return prisma.datasetEntry.findMany({
    where: { status: "approved" },
    orderBy: { createdAt: "asc" },
    select: {
      kaithiImagePath: true,
      hindiTranslation: true,
    },
  });
}

export async function getApprovedExportStats(): Promise<{
  totalApproved: number;
  totalImages: number;
  totalTranslations: number;
}> {
  const [totalApproved, totalImages, totalTranslations] = await Promise.all([
    prisma.datasetEntry.count({ where: { status: "approved" } }),
    prisma.datasetEntry.count({
      where: { status: "approved", kaithiImagePath: { not: null } },
    }),
    prisma.datasetEntry.count({
      where: {
        status: "approved",
        hindiTranslation: { not: "" },
      },
    }),
  ]);

  return { totalApproved, totalImages, totalTranslations };
}
