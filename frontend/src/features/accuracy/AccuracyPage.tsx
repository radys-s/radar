import type { AccuracyReportV1, DeviceAccuracyV1, DeviceV1 } from "../../api/types";
import type { ApiResource } from "../../hooks/useApiResource";
import { AsyncState, EmptyState } from "../../components/AsyncState";
import { PageHeader } from "../../components/PageHeader";
import { Reveal } from "../../motion/Reveal";

interface AccuracyPageProps {
  accuracy: ApiResource<AccuracyReportV1>;
  devices: ApiResource<DeviceV1[]>;
}

const percent = (value: number | null) => (value === null ? "—" : `${Math.round(value * 100)} %`);

function deviceLabel(devices: DeviceV1[] | null, id: string): string {
  const device = devices?.find((item) => item.id === id);
  return device?.reported_name || device?.mac || id;
}

export function AccuracyPage({ accuracy, devices }: AccuracyPageProps) {
  return (
    <div className="page">
      <PageHeader
        eyebrow="Důvěra v odhad"
        title="Přesnost"
        description="Každé měření se posoudí modelem, který ho při učení neviděl. Tak zjistíte, jestli odhad pokoje platí i při další návštěvě."
        lastRefreshedAt={accuracy.lastRefreshedAt}
      />
      <AsyncState resource={accuracy} loadingLabel="Počítám přesnost…">
        {(report) =>
          report.devices.length === 0 ? (
            <EmptyState
              title="Zatím není co ověřovat"
              description="Přesnost jde spočítat, až změříte aspoň dva pokoje. Každý pokoj pak změřte podruhé, v jinou dobu."
            />
          ) : (
            report.devices.map((device) => (
              <DevicePanel key={device.device_id} device={device} devices={devices.data} />
            ))
          )
        }
      </AsyncState>
    </div>
  );
}

function DevicePanel({ device, devices }: { device: DeviceAccuracyV1; devices: DeviceV1[] | null }) {
  const title = deviceLabel(devices, device.device_id);

  if (device.status === "insufficient_data") {
    return (
      <Reveal as="section" className="panel accuracy-panel">
        <div className="panel-heading"><div><h2>{title}</h2></div></div>
        <p className="inline-notice">
          Přesnost zatím nejde změřit. Potřebujete aspoň dva pokoje a u každého dvě dokončená měření v různou dobu.
          Čísla si Radar raději nevymýšlí.
        </p>
      </Reveal>
    );
  }

  const zoneName = new Map(device.zones.map((item) => [item.zone.id, item.zone.name]));
  const columns = [...new Set(device.confusion.map((cell) => cell.predicted_zone_id))];
  const count = (actual: string, predicted: string | null) =>
    device.confusion.find((cell) => cell.actual_zone_id === actual && cell.predicted_zone_id === predicted)?.count ?? 0;

  return (
    <Reveal as="section" className="panel accuracy-panel">
      <div className="panel-heading">
        <div>
          <h2>{title}</h2>
          <p>{device.correct} z {device.tested} ověřovacích měření určeno správně</p>
        </div>
        <strong className="accuracy-total">{percent(device.accuracy)}</strong>
      </div>
      <table className="accuracy-table">
        <caption>Skutečný pokoj (řádky) a co Radar odhadl (sloupce)</caption>
        <thead>
          <tr>
            <th scope="col">Skutečně</th>
            {columns.map((id) => (
              <th key={id ?? "none"} scope="col">{id === null ? "Nenalezeno" : zoneName.get(id) ?? "?"}</th>
            ))}
            <th scope="col">Úspěšnost</th>
          </tr>
        </thead>
        <tbody>
          {device.zones.map(({ zone, accuracy }) => (
            <tr key={zone.id}>
              <th scope="row">{zone.name}</th>
              {columns.map((id) => {
                const value = count(zone.id, id);
                return (
                  <td data-correct={id === zone.id} data-empty={value === 0} key={id ?? "none"}>
                    {value}
                  </td>
                );
              })}
              <td>{percent(accuracy)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Reveal>
  );
}
