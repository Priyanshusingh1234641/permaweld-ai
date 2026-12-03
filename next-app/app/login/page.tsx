"use client";
import * as React from "react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { AnimatePresence, motion, useAnimation, useReducedMotion } from "motion/react";
import { choosePerson, login, resendCode, resetPassword, verifyCode } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";
import {
  isChooseIdentity,
  isMustReset,
  isPendingTwoFactor,
  type AuthUser,
  type ChooseIdentityResponse,
  type ChoosePersonResponse,
} from "@/types/auth";
import { useAuthStore, ROLE_HOME } from "@/stores/auth-store";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { AnimatedBackground } from "@/components/login/animated-background";
import { GlassCard } from "@/components/login/glass-card";
import { LogoMark } from "@/components/login/logo-mark";
import { OtpInput } from "@/components/login/otp-input";
import { useCardMorph, type MorphScreen } from "@/components/login/use-card-morph";

const loginSchema = z.object({
  username: z.string().min(1, "Username is required"),
  password: z.string().min(1, "Password is required"),
});
type LoginForm = z.infer<typeof loginSchema>;

const resetSchema = z.object({
  newPassword: z.string().min(8, "Minimum 8 characters"),
});
type ResetForm = z.infer<typeof resetSchema>;

const RESEND_COOLDOWN_SECONDS = 60;
const SUCCESS_ANIMATION_MS = 550;

function Spinner() {
  return (
    <svg className="h-4 w-4 animate-spin" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path className="opacity-90" fill="currentColor" d="M12 2a10 10 0 0 1 10 10h-4a6 6 0 0 0-6-6V2z" />
    </svg>
  );
}

function ArrowIcon() {
  return (
    <svg className="h-4 w-4" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M5 12h14M13 6l6 6-6 6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg viewBox="0 0 52 52" className="h-14 w-14" aria-hidden="true">
      <motion.circle
        cx="26"
        cy="26"
        r="24"
        fill="none"
        stroke="var(--primary)"
        strokeWidth="2.5"
        initial={{ pathLength: 0 }}
        animate={{ pathLength: 1 }}
        transition={{ duration: 0.4, ease: "easeOut" }}
      />
      <motion.path
        d="M15 27 L23 35 L38 18"
        fill="none"
        stroke="var(--primary)"
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
        initial={{ pathLength: 0 }}
        animate={{ pathLength: 1 }}
        transition={{ duration: 0.35, ease: "easeOut", delay: 0.3 }}
      />
    </svg>
  );
}

const easeOut: [number, number, number, number] = [0.2, 0.8, 0.2, 1];

const contentVariants = {
  initial: { opacity: 0, y: -8 },
  animate: { opacity: 1, y: 0, transition: { duration: 0.35, ease: easeOut } },
  exit: { opacity: 0, y: 12, transition: { duration: 0.2 } },
};

export default function LoginPage() {
  const router = useRouter();
  const setSession = useAuthStore((s) => s.setSession);
  const [resetToken, setResetToken] = React.useState<string | null>(null);
  const [loginToken, setLoginToken] = React.useState<string | null>(null);
  // Multi-person accounts — "Who are you?" when an account has more than
  // one person; auto-skipped (never set) for 0 or 1 person.
  const [identityChoice, setIdentityChoice] = React.useState<ChooseIdentityResponse | null>(null);
  const [choosingPerson, setChoosingPerson] = React.useState(false);
  const [formError, setFormError] = React.useState<string | null>(null);
  const [resendStatus, setResendStatus] = React.useState<string | null>(null);

  // Login-code entry (Step 2) — presentation-only state. `code` is the
  // exact same logical string app/login/page.tsx has always sent to
  // verifyCode()/resendCode(); it just comes from the 6-box OtpInput (or
  // the recovery-code toggle's plain field) now instead of a
  // react-hook-form-registered single <Input>.
  const [code, setCode] = React.useState("");
  const [codeFieldError, setCodeFieldError] = React.useState<string | null>(null);
  const [verifying, setVerifying] = React.useState(false);
  const [useRecoveryCode, setUseRecoveryCode] = React.useState(false);
  const [resendCooldown, setResendCooldown] = React.useState(0);

  // Success check-mark (owner request, 2026-11-30) — purely a short
  // visual beat before the exact same redirect this page always did; no
  // existing test asserts on navigation timing, so this delay changes
  // nothing any test depends on.
  const [successVisible, setSuccessVisible] = React.useState(false);

  const reducedMotion = useReducedMotion();
  const shakeControls = useAnimation();

  const loginForm = useForm<LoginForm>({ resolver: zodResolver(loginSchema) });
  const resetForm = useForm<ResetForm>({ resolver: zodResolver(resetSchema) });

  const currentScreen: MorphScreen = resetToken ? "reset" : loginToken ? "code" : identityChoice ? "chooseIdentity" : "login";
  const morph = useCardMorph(currentScreen);
  // Set right before a state change that bounces the user back to a
  // PREVIOUS step because of an error (never for a deliberate forward
  // step) — see onChoosePerson's catch block below and
  // use-card-morph.ts's own goToInstant() docs.
  const skipMorphAnimation = React.useRef(false);
  React.useEffect(() => {
    if (skipMorphAnimation.current) {
      morph.goToInstant(currentScreen);
      skipMorphAnimation.current = false;
    } else {
      morph.goTo(currentScreen);
    }
    // morph.goTo/goToInstant are stable-ish (memoized on screen/
    // reducedMotion) and intentionally not listed — only `currentScreen`
    // changing should ever trigger a transition.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentScreen]);

  React.useEffect(() => {
    if (resendCooldown <= 0) return undefined;
    const id = setTimeout(() => setResendCooldown((s) => Math.max(0, s - 1)), 1000);
    return () => clearTimeout(id);
  }, [resendCooldown]);

  function triggerShake() {
    shakeControls.start({ x: [0, -8, 8, -6, 6, -3, 3, 0], transition: { duration: 0.4 } });
  }

  function completeWithSuccess(accessToken: string, user: AuthUser) {
    setSuccessVisible(true);
    setTimeout(() => {
      setSession(accessToken, user);
      router.push(ROLE_HOME[user.role] ?? "/dashboard");
    }, SUCCESS_ANIMATION_MS);
  }

  // Shared by onLogin (0/1-person accounts resolve straight through) and
  // onChoosePerson (the explicit "Who are you?" pick) — both land on the
  // exact same next step: a real session, or a login code to enter.
  function continueFromSessionOrCode(data: ChoosePersonResponse) {
    if (isPendingTwoFactor(data)) {
      setIdentityChoice(null);
      setLoginToken(data.loginToken);
      setResendCooldown(RESEND_COOLDOWN_SECONDS);
      return;
    }
    setIdentityChoice(null);
    completeWithSuccess(data.accessToken, data.user);
  }

  async function onLogin(values: LoginForm) {
    setFormError(null);
    try {
      const data = await login(values.username, values.password);
      if (isMustReset(data)) {
        setResetToken(data.resetToken);
        return;
      }
      if (isChooseIdentity(data)) {
        setIdentityChoice(data);
        return;
      }
      continueFromSessionOrCode(data);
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
      triggerShake();
    }
  }

  async function onChoosePerson(personId: string) {
    if (!identityChoice) return;
    setFormError(null);
    setChoosingPerson(true);
    try {
      const data = await choosePerson(identityChoice.accountToken, personId);
      continueFromSessionOrCode(data);
    } catch (err) {
      const message = err instanceof ApiError && typeof (err.body as { error?: string })?.error === "string"
        ? (err.body as { error: string }).error
        : "Something went wrong — please log in again.";
      setFormError(message);
      skipMorphAnimation.current = true;
      setIdentityChoice(null);
      triggerShake();
    } finally {
      setChoosingPerson(false);
    }
  }

  async function onReset(values: ResetForm) {
    if (!resetToken) return;
    setFormError(null);
    try {
      const data = await resetPassword(resetToken, values.newPassword);
      completeWithSuccess(data.accessToken, data.user);
    } catch {
      setFormError("Could not set new password — try logging in again");
      triggerShake();
    }
  }

  async function onVerifyCode(e: React.FormEvent) {
    e.preventDefault();
    if (!loginToken) return;
    if (!code.trim()) {
      setCodeFieldError("Enter the code");
      return;
    }
    setCodeFieldError(null);
    setFormError(null);
    setVerifying(true);
    try {
      const data = await verifyCode(loginToken, code);
      completeWithSuccess(data.accessToken, data.user);
    } catch (err) {
      const message = err instanceof ApiError && typeof (err.body as { error?: string })?.error === "string"
        ? (err.body as { error: string }).error
        : "Incorrect code.";
      setFormError(message);
      triggerShake();
    } finally {
      setVerifying(false);
    }
  }

  async function onResendCode() {
    if (!loginToken) return;
    setResendStatus(null);
    setFormError(null);
    try {
      await resendCode(loginToken);
      setResendStatus("A new code has been sent.");
      setResendCooldown(RESEND_COOLDOWN_SECONDS);
    } catch (err) {
      const message = err instanceof ApiError && typeof (err.body as { error?: string })?.error === "string"
        ? (err.body as { error: string }).error
        : "Could not resend the code.";
      setFormError(message);
      triggerShake();
    }
  }

  function handleBackToSignIn() {
    setLoginToken(null);
    setFormError(null);
    setCode("");
    setCodeFieldError(null);
    setResendStatus(null);
    setUseRecoveryCode(false);
    setResendCooldown(0);
  }

  const showingPlaceholder = !reducedMotion && morph.phase === "logo";

  return (
    <div className="relative flex min-h-screen items-center justify-center px-4 py-10 login-aurora">
      <AnimatedBackground />
      <div className="relative z-10 w-full max-w-sm">
        {successVisible ? (
          <GlassCard className="flex items-center justify-center p-10">
            <motion.div initial={{ scale: 0.7, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ duration: 0.3 }}>
              <CheckIcon />
            </motion.div>
          </GlassCard>
        ) : (
          <GlassCard layout animate={shakeControls} transition={{ layout: { duration: 0.35, ease: easeOut } }} className={showingPlaceholder ? "p-6" : "p-8"}>
            <AnimatePresence mode="wait">
              {showingPlaceholder ? (
                <motion.div
                  key="placeholder"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                  className="relative flex h-28 w-28 items-center justify-center"
                >
                  <LogoMark />
                  <motion.span
                    key={morph.screen}
                    className="absolute inset-0 m-auto h-[70%] w-[70%] rounded-full border-2"
                    style={{ borderColor: "var(--login-glow)" }}
                    initial={{ scale: 0.3, opacity: 0.7 }}
                    animate={{ scale: 1.9, opacity: 0 }}
                    transition={{ duration: 0.4, ease: "easeOut", delay: 0.2 }}
                  />
                </motion.div>
              ) : (
                <motion.div key={morph.screen} variants={contentVariants} initial="initial" animate="animate" exit="exit">
                  {morph.screen === "login" && (
                    <div>
                      <div className="mb-6 text-center">
                        <h1 className="font-display mb-1 text-2xl font-semibold tracking-tight">
                          <span style={{ color: "var(--foreground)" }}>Welcome </span>
                          <span style={{ color: "var(--primary)" }}>Back</span>
                        </h1>
                        <p className="text-sm text-muted-foreground">Sign in to Permaweld AI</p>
                      </div>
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
                        {formError && (
                          <p role="alert" className="text-sm text-danger">
                            {formError}
                          </p>
                        )}
                        <Button type="submit" className="w-full gap-2" disabled={loginForm.formState.isSubmitting}>
                          {loginForm.formState.isSubmitting ? (
                            <>
                              <Spinner /> Signing in…
                            </>
                          ) : (
                            <>
                              Sign in <ArrowIcon />
                            </>
                          )}
                        </Button>
                      </form>
                    </div>
                  )}

                  {morph.screen === "reset" && (
                    <div>
                      <div className="mb-6 text-center">
                        <h1 className="font-display mb-1 text-2xl font-semibold tracking-tight text-foreground">Set a new password</h1>
                        <p className="text-sm text-muted-foreground">First-time security upgrade — min 8 characters.</p>
                      </div>
                      <form onSubmit={resetForm.handleSubmit(onReset)} className="space-y-4" noValidate>
                        <div className="space-y-1.5">
                          <Label htmlFor="newPassword">New password</Label>
                          <Input id="newPassword" type="password" autoFocus {...resetForm.register("newPassword")} />
                          {resetForm.formState.errors.newPassword && (
                            <p className="text-xs text-danger">{resetForm.formState.errors.newPassword.message}</p>
                          )}
                        </div>
                        {formError && (
                          <p role="alert" className="text-sm text-danger">
                            {formError}
                          </p>
                        )}
                        <Button type="submit" className="w-full gap-2" disabled={resetForm.formState.isSubmitting}>
                          {resetForm.formState.isSubmitting ? (
                            <>
                              <Spinner /> Saving…
                            </>
                          ) : (
                            "Set password & continue"
                          )}
                        </Button>
                      </form>
                    </div>
                  )}

                  {morph.screen === "chooseIdentity" && identityChoice && (
                    <div>
                      <div className="mb-6 text-center">
                        <h1 className="font-display mb-1 text-2xl font-semibold tracking-tight text-foreground">Who are you?</h1>
                        <p className="text-sm text-muted-foreground">Pick your name to continue.</p>
                      </div>
                      <div className="space-y-4">
                        <div className="space-y-2">
                          {identityChoice.people.map((p) => (
                            <Button
                              key={p.id}
                              type="button"
                              variant="outline"
                              className="w-full justify-start"
                              disabled={!p.available || choosingPerson}
                              title={p.available ? undefined : "Not available — contact your administrator"}
                              onClick={() => onChoosePerson(p.id)}
                            >
                              {p.name}
                            </Button>
                          ))}
                        </div>
                        {formError && (
                          <p role="alert" className="text-sm text-danger">
                            {formError}
                          </p>
                        )}
                      </div>
                    </div>
                  )}

                  {morph.screen === "code" && (
                    <div>
                      <div className="mb-6 text-center">
                        <h1 className="font-display mb-1 text-2xl font-semibold tracking-tight text-foreground">Verify it&apos;s you</h1>
                        <p className="text-sm text-muted-foreground">
                          Enter the 6-digit code — emailed to you, or given to you by your administrator.
                        </p>
                      </div>
                      <form onSubmit={onVerifyCode} className="space-y-4" noValidate>
                        <div className="space-y-2">
                          <p className="text-center text-sm font-medium text-foreground">Login code</p>
                          {useRecoveryCode ? (
                            <Input
                              aria-label="Recovery code"
                              autoFocus
                              autoComplete="one-time-code"
                              placeholder="Recovery code"
                              value={code}
                              onChange={(e) => setCode(e.target.value)}
                            />
                          ) : (
                            <OtpInput length={6} value={code} onChange={setCode} autoFocus label="Login code" />
                          )}
                          {codeFieldError && <p className="text-center text-xs text-danger">{codeFieldError}</p>}
                        </div>
                        {formError && (
                          <p role="alert" className="text-sm text-danger">
                            {formError}
                          </p>
                        )}
                        {resendStatus && <p className="text-center text-xs text-muted-foreground">{resendStatus}</p>}
                        <Button type="submit" className="w-full gap-2" disabled={verifying}>
                          {verifying ? (
                            <>
                              <Spinner /> Verifying…
                            </>
                          ) : (
                            "Verify & continue"
                          )}
                        </Button>
                        <div className="flex flex-col items-center gap-2">
                          <Button type="button" variant="outline" className="w-full" onClick={onResendCode}>
                            Resend code
                          </Button>
                          {resendCooldown > 0 && (
                            <p className="text-xs text-muted-foreground">You can resend in {resendCooldown}s</p>
                          )}
                          <button
                            type="button"
                            className="text-xs text-accent underline-offset-2 hover:underline"
                            onClick={() => {
                              setUseRecoveryCode((v) => !v);
                              setCode("");
                              setCodeFieldError(null);
                            }}
                          >
                            {useRecoveryCode ? "Use the 6-digit code instead" : "Use a recovery code"}
                          </button>
                          <button
                            type="button"
                            className="text-xs text-muted-foreground hover:text-foreground"
                            onClick={handleBackToSignIn}
                          >
                            ← Back to sign in
                          </button>
                        </div>
                      </form>
                    </div>
                  )}
                </motion.div>
              )}
            </AnimatePresence>
          </GlassCard>
        )}
      </div>
    </div>
  );
}
