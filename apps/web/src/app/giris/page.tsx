import { AuthForm } from "../../components/auth-form";

export const metadata = {
  title: "Giriş yap — BDM Media",
};

export default function GirisPage() {
  return <AuthForm mode="login" />;
}
