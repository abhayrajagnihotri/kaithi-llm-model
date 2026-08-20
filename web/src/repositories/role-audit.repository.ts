import type { Role } from "@prisma/client";

import { prisma } from "@/lib/prisma";

export async function createRoleChangeAudit(data: {
  targetUserId: string;
  targetEmail: string;
  adminUserId: string;
  adminEmail: string;
  previousRole: Role;
  newRole: Role;
}) {
  return prisma.roleChangeAudit.create({ data });
}
