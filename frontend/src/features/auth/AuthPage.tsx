import { useState, type FormEvent } from "react";
import { api, ApiError } from "../../api/client";
import type {
  AccessRequestReceiptV1,
  AccessRequestStatusV1,
  AuthSessionV1,
} from "../../api/types";
import { motion } from "motion/react";
import {
  DURATION,
  EASE_DRIVE,
  STAGGER,
  fadeUp,
  staggerContainer,
  staticVariants,
} from "../../motion/tokens";
import { useStaticMotion } from "../../motion/useStaticMotion";

type AuthView = "setup" | "login" | "request" | "status" | "invite";

interface AuthPageProps {
  bootstrapRequired: boolean;
  onAuthenticated: (session: AuthSessionV1) => void;
}

function messageFrom(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback;
}

function currentStatusCode(): string {
  return new URLSearchParams(window.location.search).get("status")?.trim() ?? "";
}

function replaceStatusCode(statusCode: string): void {
  const url = new URL(window.location.href);
  if (statusCode) url.searchParams.set("status", statusCode);
  else url.searchParams.delete("status");
  window.history.replaceState({}, "", url);
}

export function AuthPage({ bootstrapRequired, onAuthenticated }: AuthPageProps) {
  const initialCode = currentStatusCode();
  const [view, setView] = useState<AuthView>(
    bootstrapRequired ? "setup" : initialCode ? "status" : "login",
  );
  const [statusCode, setStatusCode] = useState(initialCode);
  const [status, setStatus] = useState<AccessRequestStatusV1 | null>(null);

  function openView(nextView: AuthView) {
    setView(nextView);
    if (nextView === "login" || nextView === "request") {
      replaceStatusCode("");
      setStatus(null);
    }
  }

  const reduced = useStaticMotion();
  const intro = reduced ? staticVariants : staggerContainer(STAGGER.loose, 0.1);
  const item = reduced ? staticVariants : fadeUp;

  return (
    <main className="auth-page">
      <motion.section
        className="auth-intro"
        aria-labelledby="auth-product-title"
        variants={intro}
        initial="hidden"
        animate="visible"
      >
        <motion.div className="auth-brand" variants={item}>
          <span className="brand-mark" aria-hidden="true">
            <span className="brand-orbit brand-orbit-outer" />
            <span className="brand-orbit brand-orbit-inner" />
            <span className="brand-core" />
          </span>
          <strong>RADAR</strong>
        </motion.div>
        <div className="auth-intro-copy">
          <motion.span className="eyebrow" variants={item}>Správa domácí sítě</motion.span>
          <motion.h1
            id="auth-product-title"
            variants={item}
            transition={{ duration: DURATION.cinematic, ease: EASE_DRIVE }}
          >
            Zařízení a místnosti na jednom místě.
          </motion.h1>
          <motion.p variants={item}>
            Přehled klientů routeru, historie měření a odhad místnosti podle
            kalibračních vzorků.
          </motion.p>
        </div>
        <motion.ol className="auth-process" aria-label="Základní postup" variants={intro}>
          <motion.li variants={item}><span>01</span><p>Načíst snapshot zařízení</p></motion.li>
          <motion.li variants={item}><span>02</span><p>Vytvořit zóny místností</p></motion.li>
          <motion.li variants={item}><span>03</span><p>Provést kalibraci</p></motion.li>
        </motion.ol>
      </motion.section>

      <motion.section
        className="auth-card"
        aria-label="Přístup do Radaru"
        variants={item}
        initial="hidden"
        animate="visible"
        transition={{ delay: reduced ? 0 : 0.25, duration: DURATION.slow, ease: EASE_DRIVE }}
      >
        <header className="auth-card-header">
          <span className="eyebrow">Lokální přístup</span>
          <h2>
            {view === "setup" && "Vytvoření prvního admina"}
            {view === "login" && "Přihlášení"}
            {view === "request" && "Žádost o přístup"}
            {view === "status" && "Stav žádosti"}
            {view === "invite" && "Dokončení účtu"}
          </h2>
        </header>

        {view === "setup" && <BootstrapForm onAuthenticated={onAuthenticated} />}
        {view === "login" && (
          <LoginForm
            onAuthenticated={onAuthenticated}
            onRequest={() => openView("request")}
            onStatus={() => openView("status")}
          />
        )}
        {view === "request" && (
          <AccessRequestForm
            onBack={() => openView("login")}
            onCreated={(receipt) => {
              setStatusCode(receipt.status_code);
              replaceStatusCode(receipt.status_code);
              setView("status");
            }}
          />
        )}
        {view === "status" && (
          <RequestStatusForm
            initialStatus={status}
            onBack={() => openView("login")}
            onCodeChange={(code) => {
              setStatusCode(code);
              replaceStatusCode(code);
            }}
            onInvite={(result) => {
              setStatus(result);
              setView("invite");
            }}
            statusCode={statusCode}
          />
        )}
        {view === "invite" && status?.invite_token && (
          <InviteForm
            inviteToken={status.invite_token}
            onAuthenticated={onAuthenticated}
            onBack={() => setView("status")}
          />
        )}
      </motion.section>
    </main>
  );
}

function BootstrapForm({
  onAuthenticated,
}: {
  onAuthenticated: (session: AuthSessionV1) => void;
}) {
  const [displayName, setDisplayName] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (password !== confirmation) {
      setError("Hesla se neshodují.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      onAuthenticated(
        await api.bootstrapAdmin(displayName.trim(), username.trim(), password),
      );
    } catch (caught) {
      setError(messageFrom(caught, "Prvního admina se nepodařilo vytvořit."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="auth-form" onSubmit={submit}>
      <p className="form-intro">
        Toto je první spuštění. Vytvořte svůj admin účet; přednastavené heslo neexistuje.
      </p>
      <label htmlFor="setup-name">Zobrazované jméno</label>
      <input
        autoComplete="name"
        id="setup-name"
        maxLength={100}
        onChange={(event) => setDisplayName(event.target.value)}
        required
        value={displayName}
      />
      <label htmlFor="setup-username">Uživatelské jméno</label>
      <input
        autoCapitalize="none"
        autoComplete="username"
        id="setup-username"
        maxLength={32}
        minLength={3}
        onChange={(event) => setUsername(event.target.value)}
        pattern="[a-zA-Z0-9._-]{3,32}"
        required
        value={username}
      />
      <p className="field-hint">3–32 znaků: písmena, čísla, tečka, pomlčka nebo podtržítko.</p>
      <label htmlFor="setup-password">Heslo</label>
      <input
        autoComplete="new-password"
        id="setup-password"
        maxLength={128}
        minLength={10}
        onChange={(event) => setPassword(event.target.value)}
        required
        type="password"
        value={password}
      />
      <label htmlFor="setup-password-confirm">Heslo znovu</label>
      <input
        autoComplete="new-password"
        id="setup-password-confirm"
        maxLength={128}
        minLength={10}
        onChange={(event) => setConfirmation(event.target.value)}
        required
        type="password"
        value={confirmation}
      />
      {error && <p className="form-error" role="alert">{error}</p>}
      <button className="button button-primary" disabled={busy} type="submit">
        {busy ? "Vytvářím účet…" : "Vytvořit admin účet"}
      </button>
    </form>
  );
}

function LoginForm({
  onAuthenticated,
  onRequest,
  onStatus,
}: {
  onAuthenticated: (session: AuthSessionV1) => void;
  onRequest: () => void;
  onStatus: () => void;
}) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onAuthenticated(await api.login(username.trim(), password));
    } catch (caught) {
      setError(messageFrom(caught, "Přihlášení se nepodařilo."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="auth-form" onSubmit={submit}>
      <label htmlFor="login-username">Uživatelské jméno</label>
      <input
        autoComplete="username"
        id="login-username"
        onChange={(event) => setUsername(event.target.value)}
        required
        value={username}
      />
      <label htmlFor="login-password">Heslo</label>
      <input
        autoComplete="current-password"
        id="login-password"
        onChange={(event) => setPassword(event.target.value)}
        required
        type="password"
        value={password}
      />
      {error && <p className="form-error" role="alert">{error}</p>}
      <button className="button button-primary" disabled={busy} type="submit">
        {busy ? "Přihlašuji…" : "Přihlásit se"}
      </button>
      <div className="auth-secondary-actions">
        <button className="text-button" onClick={onRequest} type="button">Požádat o přístup</button>
        <button className="text-button" onClick={onStatus} type="button">Zkontrolovat žádost</button>
      </div>
    </form>
  );
}

function AccessRequestForm({
  onBack,
  onCreated,
}: {
  onBack: () => void;
  onCreated: (receipt: AccessRequestReceiptV1) => void;
}) {
  const [name, setName] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onCreated(await api.createAccessRequest(name.trim(), reason.trim()));
    } catch (caught) {
      setError(messageFrom(caught, "Žádost se nepodařilo uložit."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="auth-form" onSubmit={submit}>
      <p className="form-intro">
        Žádost se uloží do místního admin přehledu. Neposílá žádný e-mail.
      </p>
      <label htmlFor="request-name">Jméno</label>
      <input
        autoComplete="name"
        id="request-name"
        maxLength={100}
        minLength={2}
        onChange={(event) => setName(event.target.value)}
        required
        value={name}
      />
      <label htmlFor="request-reason">Proč přístup potřebujete</label>
      <textarea
        id="request-reason"
        maxLength={1000}
        minLength={5}
        onChange={(event) => setReason(event.target.value)}
        required
        rows={4}
        value={reason}
      />
      {error && <p className="form-error" role="alert">{error}</p>}
      <button className="button button-primary" disabled={busy} type="submit">
        {busy ? "Odesílám…" : "Odeslat žádost"}
      </button>
      <button className="text-button" onClick={onBack} type="button">Zpět na přihlášení</button>
    </form>
  );
}

function RequestStatusForm({
  initialStatus,
  onBack,
  onCodeChange,
  onInvite,
  statusCode,
}: {
  initialStatus: AccessRequestStatusV1 | null;
  onBack: () => void;
  onCodeChange: (code: string) => void;
  onInvite: (status: AccessRequestStatusV1) => void;
  statusCode: string;
}) {
  const [result, setResult] = useState(initialStatus);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function check(code: string) {
    if (!code.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const next = await api.getAccessRequestStatus(code.trim());
      setResult(next);
      if (next.status === "approved" && next.invite_token) onInvite(next);
    } catch (caught) {
      setResult(null);
      setError(
        caught instanceof ApiError && caught.status === 404
          ? "Kód žádosti nebyl nalezen. Zkontrolujte jeho přesný zápis."
          : messageFrom(caught, "Stav žádosti se nepodařilo načíst."),
      );
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void check(statusCode);
  }

  return (
    <form className="auth-form" onSubmit={submit}>
      <p className="form-intro">
        Kód je soukromý odkaz k žádosti. Po schválení přes něj dokončíte účet.
      </p>
      <label htmlFor="request-code">Kód žádosti</label>
      <input
        autoCapitalize="none"
        autoComplete="off"
        id="request-code"
        onChange={(event) => onCodeChange(event.target.value)}
        required
        value={statusCode}
      />
      {error && <p className="form-error" role="alert">{error}</p>}
      {result && result.status !== "approved" && (
        <div className="request-result" data-status={result.status} aria-live="polite">
          <strong>
            {result.status === "pending" && "Čeká na rozhodnutí admina"}
            {result.status === "rejected" && "Žádost byla zamítnuta"}
            {result.status === "claimed" && "Účet už byl vytvořen"}
          </strong>
          <p>Žadatel: {result.name}</p>
        </div>
      )}
      <button className="button button-primary" disabled={busy} type="submit">
        {busy ? "Kontroluji…" : "Zkontrolovat stav"}
      </button>
      <button className="text-button" onClick={onBack} type="button">Zpět na přihlášení</button>
    </form>
  );
}

function InviteForm({
  inviteToken,
  onAuthenticated,
  onBack,
}: {
  inviteToken: string;
  onAuthenticated: (session: AuthSessionV1) => void;
  onBack: () => void;
}) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (password !== confirmation) {
      setError("Hesla se neshodují.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      onAuthenticated(await api.acceptInvite(inviteToken, username.trim(), password));
      replaceStatusCode("");
    } catch (caught) {
      setError(messageFrom(caught, "Účet se nepodařilo vytvořit."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="auth-form" onSubmit={submit}>
      <p className="form-intro">Žádost je schválená. Nastavte si přihlašovací údaje.</p>
      <label htmlFor="invite-username">Uživatelské jméno</label>
      <input
        autoCapitalize="none"
        autoComplete="username"
        id="invite-username"
        maxLength={32}
        minLength={3}
        onChange={(event) => setUsername(event.target.value)}
        pattern="[a-zA-Z0-9._-]{3,32}"
        required
        value={username}
      />
      <p className="field-hint">3–32 znaků: písmena, čísla, tečka, pomlčka nebo podtržítko.</p>
      <label htmlFor="invite-password">Heslo</label>
      <input
        autoComplete="new-password"
        id="invite-password"
        maxLength={128}
        minLength={10}
        onChange={(event) => setPassword(event.target.value)}
        required
        type="password"
        value={password}
      />
      <label htmlFor="invite-password-confirm">Heslo znovu</label>
      <input
        autoComplete="new-password"
        id="invite-password-confirm"
        maxLength={128}
        minLength={10}
        onChange={(event) => setConfirmation(event.target.value)}
        required
        type="password"
        value={confirmation}
      />
      {error && <p className="form-error" role="alert">{error}</p>}
      <button className="button button-primary" disabled={busy} type="submit">
        {busy ? "Vytvářím účet…" : "Vytvořit účet"}
      </button>
      <button className="text-button" onClick={onBack} type="button">Zpět na stav žádosti</button>
    </form>
  );
}

export function AuthLoading() {
  return (
    <main className="auth-loading" aria-live="polite">
      <span className="spinner" aria-hidden="true" />
      <p>Ověřuji přihlášení…</p>
    </main>
  );
}
