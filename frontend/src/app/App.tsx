import { useCallback, useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { api, ApiError } from "../api/client";
import type { AuthSessionV1 } from "../api/types";
import { AppShell, type PageId } from "../components/AppShell";
import { NetworkBanner } from "../components/NetworkBanner";
import { AccuracyPage } from "../features/accuracy/AccuracyPage";
import { AdminPage } from "../features/admin/AdminPage";
import { AuthLoading, AuthPage } from "../features/auth/AuthPage";
import { DevicesPage } from "../features/devices/DevicesPage";
import { GuidePage } from "../features/guide/GuidePage";
import { HistoryPage } from "../features/history/HistoryPage";
import { OverviewPage } from "../features/overview/OverviewPage";
import { RangePage } from "../features/range/RangePage";
import { NetworkMapPage } from "../features/network/NetworkMapPage";
import { SourcePage } from "../features/source/SourcePage";
import { ZonesPage } from "../features/zones/ZonesPage";
import { useApiResource } from "../hooks/useApiResource";
import { useLiveEvents } from "../hooks/useLiveEvents";
import { pageVariants, staticVariants } from "../motion/tokens";
import { useStaticMotion } from "../motion/useStaticMotion";

type SessionState =
  | { status: "loading" }
  | { status: "anonymous"; bootstrapRequired: boolean }
  | { status: "authenticated"; session: AuthSessionV1 }
  | { status: "error"; message: string };

const loadHealth = (signal: AbortSignal) => api.getHealth(signal);
const loadCapabilities = (signal: AbortSignal) => api.getCapabilities(signal);
const loadDevices = (signal: AbortSignal) => api.getDevices(signal);
const loadLocations = (signal: AbortSignal) => api.getLocations(signal);
const loadActiveNetwork = (signal: AbortSignal) => api.getActiveNetwork(signal);
const loadAccuracy = (signal: AbortSignal) => api.getAccuracy(signal);
const loadZones = (signal: AbortSignal) => api.getZones(signal);

export function App() {
  const [sessionState, setSessionState] = useState<SessionState>({ status: "loading" });

  useEffect(() => {
    const controller = new AbortController();

    async function restoreSession() {
      try {
        const bootstrap = await api.getBootstrapStatus(controller.signal);
        try {
          const session = await api.getCurrentUser(controller.signal);
          if (!controller.signal.aborted) {
            setSessionState({ status: "authenticated", session });
          }
        } catch (caught) {
          if (controller.signal.aborted) return;
          if (caught instanceof ApiError && caught.status === 401) {
            setSessionState({
              status: "anonymous",
              bootstrapRequired: bootstrap.bootstrap_required,
            });
            return;
          }
          throw caught;
        }
      } catch (caught) {
        if (!controller.signal.aborted) {
          setSessionState({
            status: "error",
            message: caught instanceof Error
              ? caught.message
              : "Přihlášení se nepodařilo ověřit.",
          });
        }
      }
    }

    void restoreSession();
    return () => controller.abort();
  }, []);

  if (sessionState.status === "loading") return <AuthLoading />;

  if (sessionState.status === "error") {
    return (
      <main className="auth-loading" role="alert">
        <span className="state-symbol">!</span>
        <div>
          <strong>Radar se nemůže připojit k lokálnímu API</strong>
          <p>{sessionState.message}</p>
        </div>
        <button className="button button-secondary" onClick={() => window.location.reload()} type="button">
          Zkusit znovu
        </button>
      </main>
    );
  }

  if (sessionState.status === "anonymous") {
    return (
      <AuthPage
        bootstrapRequired={sessionState.bootstrapRequired}
        onAuthenticated={(session) => setSessionState({ status: "authenticated", session })}
      />
    );
  }

  return (
    <AuthenticatedApp
      onSignedOut={() => setSessionState({ status: "anonymous", bootstrapRequired: false })}
      session={sessionState.session}
    />
  );
}

function AuthenticatedApp({
  onSignedOut,
  session,
}: {
  onSignedOut: () => void;
  session: AuthSessionV1;
}) {
  const [activePage, setActivePage] = useState<PageId>("overview");
  const [loggingOut, setLoggingOut] = useState(false);
  const reducedMotion = useStaticMotion();
  const health = useApiResource(loadHealth);
  const capabilities = useApiResource(loadCapabilities);
  const devices = useApiResource(loadDevices);
  const locations = useApiResource(loadLocations);
  const zones = useApiResource(loadZones);
  const activeNetwork = useApiResource(loadActiveNetwork);
  const accuracy = useApiResource(loadAccuracy);
  const navigate = useCallback((page: PageId) => {
    if (page === "admin" && session.user.role !== "admin") return;
    setActivePage(page);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, [session.user.role]);
  const reloadDevices = devices.reload;
  const reloadLocations = locations.reload;
  const reloadZones = zones.reload;
  const reloadActiveNetwork = activeNetwork.reload;
  const reloadAccuracy = accuracy.reload;
  const refreshLiveData = useCallback(() => {
    reloadDevices();
    reloadLocations();
    reloadActiveNetwork();
  }, [reloadDevices, reloadLocations, reloadActiveNetwork]);
  // Potvrzená síť mění, co se smí zobrazit: znovu načíst vše, co je na ní závislé.
  const reloadAfterNetworkChange = useCallback(() => {
    reloadActiveNetwork();
    reloadDevices();
    reloadLocations();
    reloadZones();
    reloadAccuracy();
  }, [reloadActiveNetwork, reloadDevices, reloadLocations, reloadZones, reloadAccuracy]);

  useLiveEvents(refreshLiveData);

  async function logout() {
    setLoggingOut(true);
    try {
      await api.logout(session.csrf_token);
      onSignedOut();
    } catch (caught) {
      window.alert(caught instanceof Error ? caught.message : "Odhlášení se nepodařilo.");
    } finally {
      setLoggingOut(false);
    }
  }

  return (
    <AppShell
      activePage={activePage}
      banner={
        <NetworkBanner
          active={activeNetwork}
          canManage={session.user.role === "admin"}
          csrfToken={session.csrf_token}
          onChanged={reloadAfterNetworkChange}
        />
      }
      loggingOut={loggingOut}
      onLogout={() => void logout()}
      onNavigate={navigate}
      user={session.user}
    >
      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={activePage}
          variants={reducedMotion ? staticVariants : pageVariants}
          initial="hidden"
          animate="visible"
          exit="exit"
        >
      {activePage === "overview" && (
        <OverviewPage
          devices={devices}
          locations={locations}
          zones={zones}
          onStartCalibration={() => navigate("zones")}
        />
      )}
      {activePage === "devices" && (
        <DevicesPage
          devices={devices}
          onOpenSource={() => navigate("source")}
          csrfToken={session.csrf_token}
        />
      )}
      {activePage === "map" && (
        <NetworkMapPage
          devices={devices}
          locations={locations}
          zones={zones}
          activeNetwork={activeNetwork}
        />
      )}
      {activePage === "range" && (
        <RangePage
          devices={devices}
          locations={locations}
          onStartCalibration={() => navigate("zones")}
        />
      )}
      {activePage === "zones" && (
        <ZonesPage
          canManage={session.user.role === "admin"}
          csrfToken={session.csrf_token}
          devices={devices}
          zones={zones}
          onCalibrationChanged={locations.reload}
        />
      )}
      {activePage === "history" && <HistoryPage devices={devices} />}
      {activePage === "accuracy" && <AccuracyPage accuracy={accuracy} devices={devices} />}
      {activePage === "source" && (
        <SourcePage capabilities={capabilities} health={health} />
      )}
      {activePage === "guide" && (
        <GuidePage role={session.user.role} onNavigate={navigate} />
      )}
      {activePage === "admin" && session.user.role === "admin" && (
        <AdminPage csrfToken={session.csrf_token} />
      )}
        </motion.div>
      </AnimatePresence>
    </AppShell>
  );
}
