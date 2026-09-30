"use client";
import * as React from "react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { login, resetPassword } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";
import { isMustReset } from "@/types/auth";
import { useAuthStore, ROLE_HOME } from "@/stores/auth-store";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const loginSchema = z.object({
  username: z.string().min(1, "Username is required"),
  password: z.string().min(1, "Password is required"),
});
type LoginForm = z.infer<typeof loginSchema>;

const resetSchema = z.object({
  newPassword: z.string().min(8, "Minimum 8 characters"),
});
type ResetForm = z.infer<typeof resetSchema>;

export default function LoginPage() {
  const router = useRouter();
  const setSession = useAuthStore((s) => s.setSession);
  const [resetToken, setResetToken] = React.useState<string | null>(null);
  const [formError, setFormError] = React.useState<string | null>(null);

  const loginForm = useForm<LoginForm>({ resolver: zodResolver(loginSchema) });
  const resetForm = useForm<ResetForm>({ resolver: zodResolver(resetSchema) });

  async function onLogin(values: LoginForm) {
    setFormError(null);
    try {
      const data = await login(values.username, values.password);
      if (isMustReset(data)) {
        setResetToken(data.resetToken);
        return;
      }
      setSession(data.accessToken, data.user);
      router.push(ROLE_HOME[data.user.role] ?? "/dashboard");
    } catch (err) {
      // Deliberately NOT describeError() here: that helper's 401 copy
      // ("session expired, sign in again") is correct for an
      // already-authenticated API call going stale, but wrong on the
      // login form itself, where a 401 only ever means bad credentials
      // (server/src/routes/auth.routes.ts's /login route has no other
      // failure mode). Found live during Phase 8's own browser testing —
      // the generic helper was showing "session expired" for a first-time
      // wrong password.
      //
      // Phase 15 finding: the login route is also rate-limited (5
      // attempts/15min, server/src/index.ts's loginLimiter) and returns
      // 429 with its own message — that was previously swallowed into the
      // same generic "Invalid username or password" text, telling a
      // rate-limited user their password was wrong when it wasn't.
      if (err instanceof ApiError && err.status === 429) {
        setFormError("Too many login attempts. Please wait a few minutes and try again.");
      } else {
        setFormError("Invalid username or password");
      }
    }
  }

  async function onReset(values: ResetForm) {
    if (!resetToken) return;
    setFormError(null);
    try {
      const data = await resetPassword(resetToken, values.newPassword);
      setSession(data.accessToken, data.user);
      router.push(ROLE_HOME[data.user.role] ?? "/dashboard");
    } catch {
      setFormError("Could not set new password — try logging in again");
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-background px-4">
      <div className="w-full max-w-sm animate-page-in rounded-[var(--radius-card)] border border-border bg-surface p-8 shadow-card">
        <div className="mx-auto mb-5 flex h-14 w-14 items-center justify-center rounded-2xl bg-primary text-primary-foreground">
          <span className="font-display text-lg font-bold">PW</span>
        </div>
        <h1 className="font-display mb-1 text-center text-xl font-semibold tracking-tight text-foreground">Permaweld AI</h1>
        <p className="mb-6 text-center text-sm text-muted-foreground">Command Center</p>

        {!resetToken ? (
          <form onSubmit={loginForm.handleSubmit(onLogin)} className="space-y-4" noValidate>
            <div className="space-y-1.5">
              <Label htmlFor="username">Username</Label>
              <Input id="username" autoFocus autoComplete="username" {...loginForm.register("username")} />
              {loginForm.formState.errors.username && (
                <p className="text-xs text-danger">{loginForm.formState.errors.username.message}</p>
              )}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="password">Password</Label>
              <Input id="password" type="password" autoComplete="current-password" {...loginForm.register("password")} />
              {loginForm.formState.errors.password && (
                <p className="text-xs text-danger">{loginForm.formState.errors.password.message}</p>
              )}
            </div>
            {formError && <p role="alert" className="text-sm text-danger">{formError}</p>}
            <Button type="submit" className="w-full" disabled={loginForm.formState.isSubmitting}>
              {loginForm.formState.isSubmitting ? "Signing in…" : "Sign in"}
            </Button>
          </form>
        ) : (
          <form onSubmit={resetForm.handleSubmit(onReset)} className="space-y-4" noValidate>
            <p className="text-sm text-muted-foreground">
              First-time security upgrade — set a new password (min 8 characters) to continue.
            </p>
            <div className="space-y-1.5">
              <Label htmlFor="newPassword">New password</Label>
              <Input id="newPassword" type="password" autoFocus {...resetForm.register("newPassword")} />
              {resetForm.formState.errors.newPassword && (
                <p className="text-xs text-danger">{resetForm.formState.errors.newPassword.message}</p>
              )}
            </div>
            {formError && <p role="alert" className="text-sm text-danger">{formError}</p>}
            <Button type="submit" className="w-full" disabled={resetForm.formState.isSubmitting}>
              {resetForm.formState.isSubmitting ? "Saving…" : "Set password & continue"}
            </Button>
          </form>
        )}
      </div>
    </div>
  );
}
