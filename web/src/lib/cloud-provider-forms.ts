export type ProviderFieldKind = "text" | "password" | "textarea";

export type ProviderFieldDef = {
  key: string;
  label: string;
  kind: ProviderFieldKind;
  scope: "credentials" | "configuration";
  required?: boolean;
  placeholder?: string;
  hint?: string;
};

export type CloudProviderFormDef = {
  label: string;
  fields: ProviderFieldDef[];
};

export const CLOUD_PROVIDER_FORMS: Record<string, CloudProviderFormDef> = {
  digitalocean: {
    label: "DigitalOcean",
    fields: [
      {
        key: "api_token",
        label: "API Token",
        kind: "password",
        scope: "credentials",
        required: true,
        placeholder: "dop_v1_…",
        hint: "DigitalOcean → API → Personal access tokens",
      },
      {
        key: "ssh_private_key",
        label: "SSH Private Key",
        kind: "textarea",
        scope: "credentials",
        required: true,
        placeholder: "-----BEGIN OPENSSH PRIVATE KEY-----",
        hint: "Private key matching the public key uploaded in DigitalOcean",
      },
      {
        key: "ssh_key_id",
        label: "SSH Key ID",
        kind: "text",
        scope: "configuration",
        required: true,
        placeholder: "12345678",
        hint: "Settings → Security → SSH Keys → numeric ID",
      },
      {
        key: "region",
        label: "Region",
        kind: "text",
        scope: "configuration",
        required: true,
        placeholder: "nyc3",
      },
      {
        key: "ssh_username",
        label: "SSH Username",
        kind: "text",
        scope: "configuration",
        placeholder: "root",
      },
    ],
  },
  aws: {
    label: "AWS",
    fields: [
      {
        key: "access_key",
        label: "Access Key ID",
        kind: "password",
        scope: "credentials",
        required: true,
        placeholder: "AKIA…",
      },
      {
        key: "secret_key",
        label: "Secret Access Key",
        kind: "password",
        scope: "credentials",
        required: true,
      },
      {
        key: "ssh_private_key",
        label: "EC2 SSH Private Key",
        kind: "textarea",
        scope: "credentials",
        required: true,
        placeholder: "-----BEGIN RSA PRIVATE KEY-----",
        hint: "Private key for the EC2 key pair below",
      },
      {
        key: "region",
        label: "Region",
        kind: "text",
        scope: "configuration",
        required: true,
        placeholder: "us-east-1",
      },
      {
        key: "ami_id",
        label: "GPU AMI ID",
        kind: "text",
        scope: "configuration",
        required: true,
        placeholder: "ami-xxxxxxxx",
      },
      {
        key: "subnet_id",
        label: "Subnet ID",
        kind: "text",
        scope: "configuration",
        required: true,
        placeholder: "subnet-xxxxxxxx",
      },
      {
        key: "security_group_id",
        label: "Security Group ID(s)",
        kind: "text",
        scope: "configuration",
        required: true,
        placeholder: "sg-xxxxxxxx (comma-separated)",
      },
      {
        key: "key_name",
        label: "EC2 Key Pair Name",
        kind: "text",
        scope: "configuration",
        required: true,
        placeholder: "my-gpu-key",
      },
      {
        key: "iam_instance_profile",
        label: "IAM Instance Profile (optional)",
        kind: "text",
        scope: "configuration",
        placeholder: "KaithiGpuWorkerRole",
      },
    ],
  },
  runpod: {
    label: "RunPod",
    fields: [
      {
        key: "api_key",
        label: "API Key",
        kind: "password",
        scope: "credentials",
        required: true,
        placeholder: "runpod_…",
        hint: "RunPod → Settings → API Keys",
      },
      {
        key: "template_id",
        label: "Pod Template ID (optional)",
        kind: "text",
        scope: "configuration",
        placeholder: "Leave blank to deploy from docker image only",
      },
    ],
  },
};

export const CREDENTIAL_PROVIDER_OPTIONS = ["aws", "runpod", "digitalocean"] as const;

export type CredentialProviderName = (typeof CREDENTIAL_PROVIDER_OPTIONS)[number];

const SECRET_FIELD_KEYS = new Set([
  "api_token",
  "api_key",
  "access_key",
  "secret_key",
  "ssh_private_key",
]);

export function isSecretProviderField(key: string): boolean {
  return SECRET_FIELD_KEYS.has(key);
}
