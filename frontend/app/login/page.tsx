import type { Metadata } from "next";
import { Sign } from "@/components/sign";
import { SignIn } from "@/components/sign-in";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <main className="mx-auto grid w-full max-w-5xl grow items-center gap-12 px-5 py-12 md:grid-cols-[1.2fr_1fr]">
      <div>
        <div className="flex gap-2">
          <Sign category="pothole" status="open" size={84} />
          <Sign category="pothole" status="in_progress" size={84} />
          <Sign category="pothole" status="resolved" size={84} />
        </div>
        <h1 className="mt-6 max-w-[15ch] !text-5xl">See it, photograph it, get it fixed</h1>
        <p className="mt-5 max-w-[46ch] text-lg text-soft">
          Send a photo of a broken road, light, drain or bin. CivicPulse joins it with your neighbours’ reports of the
          same fault and sends one job to the right department.
        </p>
      </div>
      <div className="board p-6">
        <SignIn
          demo={[
            { email: "citizen@example.com", label: "Resident" },
            { email: "roads@example.com", label: "Roads department" },
            { email: "admin@example.com", label: "Administrator" },
          ]}
        />
      </div>
    </main>
  );
}
