import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AsyncState } from "./AsyncState";
import type { ApiResource } from "../hooks/useApiResource";

test("zobrazí chybu API a umožní opakování", async () => {
  const reload = vi.fn();
  const resource: ApiResource<string[]> = {
    data: null,
    error: new Error("Lokální API není dostupné."),
    loading: false,
    reload,
    lastRefreshedAt: null,
  };

  render(
    <AsyncState resource={resource}>
      {() => <div>Skrytý obsah</div>}
    </AsyncState>,
  );

  expect(screen.getByRole("alert")).toHaveTextContent("Lokální API není dostupné.");
  await userEvent.click(screen.getByRole("button", { name: /zkusit znovu/i }));
  expect(reload).toHaveBeenCalledOnce();
});
