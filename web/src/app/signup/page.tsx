import { SignupForm } from "@/components/auth/SignupForm";
import { AuthLayout } from "@/components/layout/AuthLayout";

export default function SignupPage() {
  return (
    <AuthLayout
      title="Create your account"
      subtitle="Register a local development user account"
      footer={
        <p>
          New accounts are assigned the <strong>user</strong> role by default
        </p>
      }
    >
      <SignupForm />
    </AuthLayout>
  );
}
