"use client";

import { useCallback, useEffect, useState } from "react";
import { Box, Download, Rocket, ShieldCheck } from "lucide-react";
import { toast } from "sonner";

import { ModelDetailModal } from "@/components/admin/ModelDetailModal";
import { AdminShell } from "@/components/layout/AdminShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { downloadBaseModel, fetchBaseModels } from "@/lib/api/mlops-client";
import {
  approveModel,
  archiveModel,
  deployModel,
  fetchActiveModel,
  fetchRegistryModels,
} from "@/lib/api/model-registry-client";
import type { BaseModelRecord } from "@/types/mlops";
import type { RegistryModel } from "@/types/model-registry";

function statusVariant(
  status: string,
): "approved" | "pending" | "rejected" | "secondary" | "default" {
  if (status === "DEPLOYED" || status === "PRODUCTION" || status === "APPROVED") {
    return "approved";
  }
  if (status === "NEEDS_REVIEW" || status === "ARCHIVED") return "rejected";
  if (
    status === "EVALUATION_PENDING" ||
    status === "EVALUATION_RUNNING" ||
    status === "TRAINED"
  ) {
    return "pending";
  }
  return "secondary";
}

export default function AdminModelsPage() {
  const [models, setModels] = useState<RegistryModel[]>([]);
  const [activeModel, setActiveModel] = useState<RegistryModel | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedModel, setSelectedModel] = useState<RegistryModel | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [baseModels, setBaseModels] = useState<BaseModelRecord[]>([]);
  const [downloadName, setDownloadName] = useState("llama-3.1-8b");
  const [downloading, setDownloading] = useState(false);

  const load = useCallback(() => {
    return Promise.all([fetchRegistryModels(), fetchActiveModel(), fetchBaseModels()])
      .then(([modelList, active, baseList]) => {
        setModels(modelList);
        setActiveModel(active);
        setBaseModels(baseList);
      })
      .catch((error) => {
        toast.error(error instanceof Error ? error.message : "Failed to load models.");
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const runAction = async (
    id: string,
    action: "approve" | "deploy" | "archive",
    fn: (modelId: string) => Promise<RegistryModel>,
  ) => {
    setBusyId(`${id}-${action}`);
    try {
      const updated = await fn(id);
      toast.success(`Model ${updated.modelName} v${updated.version} — ${action}d.`);
      await load();
      if (selectedModel?.id === id) {
        setSelectedModel(updated);
      }
    } catch (error) {
      toast.error(error instanceof Error ? error.message : `${action} failed.`);
    } finally {
      setBusyId(null);
    }
  };

  const openDetails = (model: RegistryModel) => {
    setSelectedModel(model);
    setModalOpen(true);
  };

  const handleDownloadBaseModel = async () => {
    setDownloading(true);
    try {
      await downloadBaseModel({
        name: "kaithi-llama-base",
        baseModel: downloadName,
        version: "1.0.0",
      });
      toast.success("Llama base model download queued.");
      await load();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Download failed.");
    } finally {
      setDownloading(false);
    }
  };

  if (loading) {
    return <LoadingSpinner fullScreen label="Loading model registry..." />;
  }

  return (
    <AdminShell
      title="Model Management"
      description="Manage trained model versions through the full lifecycle. All promotions are admin-controlled."
    >
      <div className="space-y-8">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Download className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
              Download Base Model
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <p className="text-sm text-slate-500 dark:text-slate-400">
              Download Llama 3.1 8B from HuggingFace. Set HUGGINGFACE_TOKEN in server env for
              gated models.
            </p>
            <div className="flex flex-wrap items-end gap-3">
              <div className="min-w-[240px]">
                <Input
                  label="Base model key"
                  value={downloadName}
                  onChange={(e) => setDownloadName(e.target.value)}
                  placeholder="llama-3.1-8b"
                />
              </div>
              <Button loading={downloading} onClick={() => void handleDownloadBaseModel()}>
                <Download className="h-4 w-4" />
                Download Llama 3.1 8B
              </Button>
            </div>
            {baseModels.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-left text-slate-500 dark:border-slate-700">
                      <th className="px-3 py-2">Name</th>
                      <th className="px-3 py-2">HuggingFace ID</th>
                      <th className="px-3 py-2">Status</th>
                      <th className="px-3 py-2">Progress</th>
                      <th className="px-3 py-2">Size</th>
                    </tr>
                  </thead>
                  <tbody>
                    {baseModels.map((base) => (
                      <tr key={base.id} className="border-b border-slate-100 dark:border-slate-800">
                        <td className="px-3 py-3 font-medium">{base.name}</td>
                        <td className="px-3 py-3 font-mono text-xs">{base.huggingfaceId}</td>
                        <td className="px-3 py-3">
                          <Badge variant={base.status === "READY" ? "approved" : "pending"}>
                            {base.status}
                          </Badge>
                        </td>
                        <td className="px-3 py-3 tabular-nums">{Math.round(base.downloadProgress)}%</td>
                        <td className="px-3 py-3 tabular-nums">
                          {base.sizeGb ? `${base.sizeGb} GB` : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Rocket className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
              Active Production Model
            </CardTitle>
          </CardHeader>
          <CardContent>
            {activeModel ? (
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <p className="text-lg font-semibold text-slate-900 dark:text-white">
                    {activeModel.modelName} v{activeModel.version}
                  </p>
                  <p className="text-sm text-slate-500 dark:text-slate-400">
                    Accuracy: {activeModel.accuracy.toFixed(2)}% · Deployed{" "}
                    {activeModel.deployedAt
                      ? new Date(activeModel.deployedAt).toLocaleString()
                      : "—"}
                  </p>
                </div>
                <Badge variant="approved">{activeModel.status}</Badge>
              </div>
            ) : (
              <p className="text-sm text-slate-500 dark:text-slate-400">
                No model is currently deployed. Approve and deploy a model below.
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>All Models ({models.length})</CardTitle>
          </CardHeader>
          <CardContent>
            {models.length === 0 ? (
              <div className="py-10 text-center">
                <Box className="mx-auto h-8 w-8 text-slate-400" />
                <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
                  No models in registry. Complete a training job first.
                </p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-left text-slate-500 dark:border-slate-700 dark:text-slate-400">
                      <th className="px-3 py-2 font-medium">Model</th>
                      <th className="px-3 py-2 font-medium">Version</th>
                      <th className="px-3 py-2 font-medium">Status</th>
                      <th className="px-3 py-2 font-medium">Eval score</th>
                      <th className="px-3 py-2 font-medium">Dataset</th>
                      <th className="px-3 py-2 font-medium">Created</th>
                      <th className="px-3 py-2 font-medium">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {models.map((model) => (
                      <tr
                        key={model.id}
                        className="border-b border-slate-100 last:border-0 dark:border-slate-800"
                      >
                        <td className="px-3 py-3">
                          <button
                            type="button"
                            onClick={() => openDetails(model)}
                            className="font-medium text-indigo-600 hover:underline dark:text-indigo-400"
                          >
                            {model.modelName}
                          </button>
                        </td>
                        <td className="px-3 py-3 font-mono text-xs">{model.version}</td>
                        <td className="px-3 py-3">
                          <Badge variant={statusVariant(model.status)}>{model.status}</Badge>
                        </td>
                        <td className="px-3 py-3 tabular-nums">
                          {model.accuracy > 0 ? `${model.accuracy.toFixed(2)}%` : "—"}
                        </td>
                        <td className="px-3 py-3 font-mono text-xs text-slate-500 dark:text-slate-400">
                          {model.datasetVersion ?? "—"}
                        </td>
                        <td className="px-3 py-3 text-xs text-slate-500 dark:text-slate-400">
                          {new Date(model.createdAt).toLocaleString()}
                        </td>
                        <td className="px-3 py-3">
                          <div className="flex flex-wrap gap-1">
                            <Button size="sm" variant="secondary" onClick={() => openDetails(model)}>
                              Details
                            </Button>
                            {(model.status === "EVALUATION_COMPLETED" ||
                              model.status === "NEEDS_REVIEW") && (
                              <Button
                                size="sm"
                                loading={busyId === `${model.id}-approve`}
                                onClick={() => runAction(model.id, "approve", approveModel)}
                              >
                                <ShieldCheck className="h-3.5 w-3.5" />
                                Approve
                              </Button>
                            )}
                            {model.status === "APPROVED" && (
                              <Button
                                size="sm"
                                loading={busyId === `${model.id}-deploy`}
                                onClick={() => runAction(model.id, "deploy", deployModel)}
                              >
                                Deploy
                              </Button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <ModelDetailModal
        model={selectedModel}
        open={modalOpen}
        onOpenChange={setModalOpen}
        onApprove={(id) => runAction(id, "approve", approveModel)}
        onDeploy={(id) => runAction(id, "deploy", deployModel)}
        onArchive={(id) => runAction(id, "archive", archiveModel)}
        busyId={busyId}
      />
    </AdminShell>
  );
}
