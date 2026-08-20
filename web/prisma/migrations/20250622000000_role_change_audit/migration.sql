-- CreateTable
CREATE TABLE "role_change_audits" (
    "id" TEXT NOT NULL,
    "targetUserId" TEXT NOT NULL,
    "targetEmail" TEXT NOT NULL,
    "adminUserId" TEXT NOT NULL,
    "adminEmail" TEXT NOT NULL,
    "previousRole" "Role" NOT NULL,
    "newRole" "Role" NOT NULL,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "role_change_audits_pkey" PRIMARY KEY ("id")
);

-- CreateIndex
CREATE INDEX "role_change_audits_targetUserId_idx" ON "role_change_audits"("targetUserId");

-- CreateIndex
CREATE INDEX "role_change_audits_adminUserId_idx" ON "role_change_audits"("adminUserId");
