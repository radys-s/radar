import { useState } from "react";
import { api } from "../../api/client";
import type { AccessRequestAdminV1 } from "../../api/types";
import { AsyncState, EmptyState } from "../../components/AsyncState";
import { PageHeader } from "../../components/PageHeader";
import { RefreshIcon } from "../../components/icons";
import { useApiResource } from "../../hooks/useApiResource";
import { formatDateTime } from "../../utils/format";
import { Reveal } from "../../motion/Reveal";

const loadPendingRequests = (signal: AbortSignal) =>
  api.getAccessRequests("pending", signal);

interface AdminPageProps {
  csrfToken: string;
}

export function AdminPage({ csrfToken }: AdminPageProps) {
  const requests = useApiResource(loadPendingRequests);
  const [workingId, setWorkingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function decide(request: AccessRequestAdminV1, decision: "approve" | "reject") {
    setWorkingId(request.id);
    setError(null);
    setNotice(null);
    try {
      if (decision === "approve") {
        await api.approveAccessRequest(request.id, csrfToken);
        setNotice(
          `${request.name}: přístup schválen. Žadatel dokončí účet přes svůj stavový odkaz.`,
        );
      } else {
        await api.rejectAccessRequest(request.id, csrfToken);
        setNotice(`${request.name}: žádost zamítnuta.`);
      }
      requests.reload();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Rozhodnutí se nepodařilo uložit.");
    } finally {
      setWorkingId(null);
    }
  }

  return (
    <div className="page">
      <PageHeader
        eyebrow="Administrace"
        title="Žádosti o přístup"
        description="Lokální fronta žádostí. Schválení zpřístupní žadateli vytvoření vlastního účtu; e-mail se neposílá."
        action={
          <button className="button button-secondary" onClick={requests.reload} type="button">
            <RefreshIcon /> Obnovit
          </button>
        }
      />

      <Reveal as="section" className="admin-summary" aria-label="Jak funguje schválení">
        <div><span>1</span><p>Uživatel odešle jméno a důvod.</p></div>
        <div><span>2</span><p>Admin žádost schválí nebo zamítne zde.</p></div>
        <div><span>3</span><p>Uživatel zkontroluje svůj kód a nastaví si účet.</p></div>
      </Reveal>

      {notice && <p className="operation-notice" role="status">{notice}</p>}
      {error && <p className="operation-notice operation-error" role="alert">{error}</p>}

      <Reveal as="section" className="panel" aria-labelledby="request-inbox-title">
        <div className="panel-heading">
          <div>
            <h2 id="request-inbox-title">Čekající žádosti</h2>
            <p>Obsah je uložený pouze v lokální databázi této instance.</p>
          </div>
          {requests.data && <span className="count-pill">{requests.data.length}</span>}
        </div>
        <AsyncState resource={requests} loadingLabel="Načítám žádosti…">
          {(items) => items.length === 0 ? (
            <EmptyState
              title="Žádná čekající žádost"
              description="Nové žádosti se zde objeví automaticky. Není potřeba kontrolovat e-mail."
            />
          ) : (
            <div className="request-list">
              {items.map((request) => (
                <article className="request-card" key={request.id}>
                  <header>
                    <div>
                      <h3>{request.name}</h3>
                      <time dateTime={request.created_at}>{formatDateTime(request.created_at)}</time>
                    </div>
                    <span className="request-status">Čeká</span>
                  </header>
                  <p>{request.reason}</p>
                  <div className="request-actions">
                    <button
                      className="button button-primary"
                      disabled={workingId !== null}
                      onClick={() => void decide(request, "approve")}
                      type="button"
                    >
                      {workingId === request.id ? "Ukládám…" : "Schválit"}
                    </button>
                    <button
                      className="button button-secondary"
                      disabled={workingId !== null}
                      onClick={() => void decide(request, "reject")}
                      type="button"
                    >
                      Zamítnout
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </AsyncState>
      </Reveal>
    </div>
  );
}

