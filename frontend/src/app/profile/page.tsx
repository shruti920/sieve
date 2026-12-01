import { Suspense } from "react";
import { Spinner } from "@/components/ui";
import { ProfileView } from "./profile-view";

export default function ProfilePage() {
  return (
    <div className="mx-auto max-w-2xl px-4 py-10">
      <h1 className="text-[2rem] font-semibold leading-[1.1] tracking-tight sm:text-h1">Your profile</h1>
      <p className="mt-2 text-muted">
        No account needed: this browser has an anonymous id. Everything Sieve keeps about you is on this page,
        and you can delete it.
      </p>
      <Suspense fallback={<div className="mt-8"><Spinner /></div>}>
        <ProfileView />
      </Suspense>
    </div>
  );
}
