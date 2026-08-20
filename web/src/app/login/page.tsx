import { LoginForm } from "@/components/auth/LoginForm";
import { AuthLayout } from "@/components/layout/AuthLayout";

export default function LoginPage() {
  return (
    <AuthLayout
      title="Welcome back"
      subtitle="Sign in with your local development account"
      footer={<p>Mock authentication — data stored in localStorage</p>}
    >
      <LoginForm />
    </AuthLayout>
  );
}
