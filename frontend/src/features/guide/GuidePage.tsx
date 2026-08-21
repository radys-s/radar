import type { UserRoleV1 } from "../../api/types";
import { PageHeader } from "../../components/PageHeader";
import { Reveal } from "../../motion/Reveal";

interface GuidePageProps {
  role: UserRoleV1;
  onNavigate: (page: "devices" | "zones" | "source" | "admin") => void;
}

export function GuidePage({ role, onNavigate }: GuidePageProps) {
  const isAdmin = role === "admin";

  return (
    <div className="page">
      <PageHeader
        eyebrow="Pracovní postup"
        title="Jak Radar nastavit"
        description="Od prvního snapshotu po odhad místnosti. Každý krok používá skutečná data z routeru."
      />

      <Reveal as="section" className="guide-grid" aria-label="Nastavení Radaru">
        <article className="guide-card">
          <span className="guide-number">01</span>
          <div>
            <p className="guide-kicker">Zařízení</p>
            <h2>Odešlete snapshot routeru</h2>
            <p>
              Zařízení se nezadávají ručně. Otevřete seznam klientů v administraci
              routeru a v doplňku klikněte „Načíst viditelná zařízení“. Zkontrolujte
              seznam a odešlete snapshot. Radar zařízení uloží podle MAC adresy.
            </p>
            <button className="inline-action" onClick={() => onNavigate("source")} type="button">
              Otevřít postup pro zdroj dat
            </button>
          </div>
        </article>

        <article className="guide-card">
          <span className="guide-number">02</span>
          <div>
            <p className="guide-kicker">Místnosti</p>
            <h2>Vytvořte obdélníkové zóny</h2>
            <p>
              Admin zadá název a rozměry místnosti v procentech plochy. Hodnoty
              Odleva a Shora určují začátek; Šířka a Výška určují obdélník.
              Potřebné jsou alespoň dvě zóny.
            </p>
            {isAdmin ? (
              <button className="inline-action" onClick={() => onNavigate("zones")} type="button">
                Vytvořit místnosti
              </button>
            ) : <p className="guide-role-note">Zóny může měnit pouze admin.</p>}
          </div>
        </article>

        <article className="guide-card">
          <span className="guide-number">03</span>
          <div>
            <p className="guide-kicker">Kalibrace</p>
            <h2>Nasbírejte vzorky v každé zóně</h2>
            <p>
              Vyberte zařízení a místnost, spusťte sběr a nechte zařízení na daném
              místě. V routeru rozbalte „Více“, v doplňku načtěte viditelná zařízení,
              vyberte stejnou MAC a spusťte „Nasbírat kalibraci (4× / 15 s)“. Potom
              sběr v Radaru zastavte a zopakujte ho ve druhé místnosti.
            </p>
            {isAdmin && (
              <button className="inline-action" onClick={() => onNavigate("zones")} type="button">
                Spustit kalibraci
              </button>
            )}
          </div>
        </article>

        <article className="guide-card">
          <span className="guide-number">04</span>
          <div>
            <p className="guide-kicker">Výsledek</p>
            <h2>Sledujte zónu a jistotu</h2>
            <p>
              Přehled ukáže pravděpodobnou místnost, jistotu odhadu a alternativu.
              Když jsou data stará nebo si jsou místnosti podobné, Radar výsledek
              označí jako nejistý místo přesného tvrzení.
            </p>
            <button className="inline-action" onClick={() => onNavigate("devices")} type="button">
              Zobrazit zařízení
            </button>
          </div>
        </article>
      </Reveal>

      {isAdmin && (
        <Reveal as="section" className="panel guide-admin" aria-labelledby="guide-admin-title">
          <div className="panel-heading">
            <div>
              <span className="section-kicker">Admin režim</span>
              <h2 id="guide-admin-title">Přístupy bez e-mailů</h2>
              <p>Žádosti i rozhodnutí zůstávají v této lokální instanci.</p>
            </div>
            <button className="button button-secondary" onClick={() => onNavigate("admin")} type="button">
              Otevřít žádosti
            </button>
          </div>
          <div className="guide-admin-copy">
            <p>
              Nový uživatel na přihlašovací stránce vyplní jméno a důvod. Vy žádost
              schválíte v Admin přehledu. Uživatel si pak přes svůj stavový odkaz
              nastaví vlastní jméno a heslo. Stavový kód se neposílá e-mailem ani se
              nezobrazuje jiným uživatelům.
            </p>
          </div>
        </Reveal>
      )}
    </div>
  );
}
