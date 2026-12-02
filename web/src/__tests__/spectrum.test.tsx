import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { inspection, matchResult, METHODS } from "../test/fixtures";
import { apiError, csvFile, mockApi, renderApp } from "../test/utils";

const CSV = "wavelength_nm,reflectance\n400,0.1\n500,0.2\n600,0.15\n";

async function upload(user: ReturnType<typeof userEvent.setup>, file = csvFile(CSV)) {
  await user.upload(screen.getByLabelText("Spectrum CSV file"), file);
}

const compareButton = () => screen.getByRole("button", { name: "Compare with references" });

describe("reflectance spectrum workflow", () => {
  it("rejects a non-CSV file before uploading", async () => {
    const { calls } = mockApi({ "GET /api/v1/methods": () => ({ body: METHODS }) });
    const user = userEvent.setup({ applyAccept: false });
    renderApp("/analyse/spectrum");
    await upload(user, new File(["x"], "notes.txt", { type: "text/plain" }));
    expect(await screen.findByText(/is not a CSV file/)).toBeInTheDocument();
    expect(calls.some((c) => c.key.startsWith("POST"))).toBe(false);
  });

  it("inspects the upload and shows units, plot data and measurements", async () => {
    const { calls } = mockApi({
      "GET /api/v1/methods": () => ({ body: METHODS }),
      "POST /api/v1/spectra/inspect": () => ({ body: inspection() }),
    });
    const user = userEvent.setup();
    renderApp("/analyse/spectrum");
    await upload(user);

    expect(await screen.findByText("3 rows passed the file checks.")).toBeInTheDocument();
    const inspect = calls.find((c) => c.key === "POST /api/v1/spectra/inspect")!;
    const form = inspect.init!.body as FormData;
    expect((form.get("file") as File).name).toBe("spectrum.csv");
    expect(form.get("wavelength_unit")).toBeNull();          // first request lets the backend detect

    expect(screen.getByRole("radio", { name: "nanometres (nm)" })).toBeChecked();
    expect(screen.getByRole("radio", { name: "fraction (0 to 1)" })).toBeChecked();
    expect(screen.getByText("Values run from 400 to 2500 (nm).")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Reflectance spectrum of the uploaded file" })).toBeInTheDocument();
    expect(screen.getByText("Peak reflectance").nextElementSibling).toHaveTextContent("0.2000");
    expect(screen.getByText("No unit conversion was needed.")).toBeInTheDocument();
  });

  it("requires a unit choice when detection is ambiguous, then re-inspects with it", async () => {
    let n = 0;
    const { calls } = mockApi({
      "GET /api/v1/methods": () => ({ body: METHODS }),
      "POST /api/v1/spectra/inspect": () => {
        n += 1;
        const base = inspection();
        if (n === 1) {
          return { body: inspection({ preparation: null, alignment: null, reference_library: null,
            units: { ...base.units!, wavelength_unit: null, units_required: true,
                     detected: { ...base.units!.detected, wavelength_unit: null, wavelength_reason: "They look like micrometres. Please confirm the unit." } } }) };
        }
        return { body: inspection({ preparation: { ...base.preparation!, conversions: ["Wavelength: micrometres multiplied by 1000 to give nanometres."] } }) };
      },
    });
    const user = userEvent.setup();
    renderApp("/analyse/spectrum");
    await upload(user);

    expect(await screen.findByText("Choose the units to continue")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "micrometres (µm)" })).not.toBeChecked();
    expect(screen.getByRole("radio", { name: "nanometres (nm)" })).not.toBeChecked();
    expect(screen.queryByRole("button", { name: "Compare with references" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("radio", { name: "micrometres (µm)" }));
    expect(await screen.findByText(/micrometres multiplied by 1000/)).toBeInTheDocument();
    const second = calls.filter((c) => c.key === "POST /api/v1/spectra/inspect")[1];
    expect((second.init!.body as FormData).get("wavelength_unit")).toBe("um");
  });

  it("requires explicit consent before resampling and then shows ranked candidates", async () => {
    const { calls } = mockApi({
      "GET /api/v1/methods": () => ({ body: METHODS }),
      "POST /api/v1/spectra/inspect": () => ({ body: inspection() }),
      "POST /api/v1/spectra/match": () => ({ body: matchResult() }),
    });
    const user = userEvent.setup();
    renderApp("/analyse/spectrum");
    await upload(user);

    expect(await screen.findByRole("heading", { name: "Resampling required" })).toBeInTheDocument();
    expect(screen.getByText("Interpolation does not create new spectral resolution")).toBeInTheDocument();
    const consent = screen.getByRole("checkbox", { name: /I approve resampling/ });
    expect(consent).not.toBeChecked();                          // unchecked by default
    expect(compareButton()).toBeDisabled();
    expect(screen.getByText("Approve resampling above to compare.")).toBeInTheDocument();

    await user.click(consent);
    expect(compareButton()).toBeEnabled();
    await user.click(compareButton());

    const results = await screen.findByRole("region", { name: "Ranked candidates" });
    const sent = calls.find((c) => c.key === "POST /api/v1/spectra/match")!.init!.body as FormData;
    expect(sent.get("resampling_consent")).toBe("true");
    expect(sent.get("method")).toBe("sam");

    // The results region holds two tables: ranked candidates and excluded references.
    const ranked = within(results).getByRole("table", { name: /ranked by/ });
    const rows = within(ranked).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(2);                               // the fixture has two candidates
    expect(rows[0]).toHaveTextContent("Kaolinite");
    expect(rows[0]).toHaveTextContent("0.002806");
    expect(within(results).getByRole("columnheader", { name: /Score \(radians; lower = closer\)/ })).toBeInTheDocument();
    expect(within(results).getByText("Scores are not probabilities or confidence levels.")).toBeInTheDocument();
    expect(within(results).getByText("A ranked candidate is not a confirmed mineral identification.")).toBeInTheDocument();
    expect(within(results).queryByText(/%/)).not.toBeInTheDocument();
    expect(within(results).getByText(/only 12 channel\(s\) are valid/)).toBeInTheDocument();      // exclusion reason
    expect(within(results).getAllByText(/linearly interpolated/).length).toBeGreaterThan(0);       // warning
    expect(within(results).getByRole("img", { name: /Your spectrum and the Kaolinite \(X1\) reference/ })).toBeInTheDocument();
    expect(within(results).getByRole("img", { name: /Residual/ })).toBeInTheDocument();
    expect(within(results).getByRole("button", { name: /Download results/ })).toBeInTheDocument();

    await user.click(within(results).getByRole("button", { name: "Show comparison with Montmorillonite" }));
    expect(within(results).getByRole("heading", { name: /rank 2, Montmorillonite/ })).toBeInTheDocument();
  });

  it("hides results when settings change after a comparison", async () => {
    mockApi({
      "GET /api/v1/methods": () => ({ body: METHODS }),
      "POST /api/v1/spectra/inspect": () => ({ body: inspection() }),
      "POST /api/v1/spectra/match": () => ({ body: matchResult() }),
    });
    const user = userEvent.setup();
    renderApp("/analyse/spectrum");
    await upload(user);
    await user.click(await screen.findByRole("checkbox", { name: /I approve resampling/ }));
    await user.click(compareButton());
    expect(await screen.findByRole("region", { name: "Ranked candidates" })).toBeInTheDocument();

    await user.click(screen.getByRole("radio", { name: "Root mean square error (RMSE)" }));
    expect(screen.queryByRole("region", { name: "Ranked candidates" })).not.toBeInTheDocument();
    expect(screen.getByText("Results hidden")).toBeInTheDocument();
  });

  it("shows API errors consistently", async () => {
    mockApi({
      "GET /api/v1/methods": () => ({ body: METHODS }),
      "POST /api/v1/spectra/inspect": () => ({ body: inspection() }),
      "POST /api/v1/spectra/match": () => apiError(503, "reference_library_unavailable", "The USGS archive is missing."),
    });
    const user = userEvent.setup();
    renderApp("/analyse/spectrum");
    await upload(user);
    await user.click(await screen.findByRole("checkbox", { name: /I approve resampling/ }));
    await user.click(compareButton());
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Reference library unavailable");
    expect(alert).toHaveTextContent("The USGS archive is missing.");
  });

  it("shows file errors from the backend and stops", async () => {
    mockApi({
      "GET /api/v1/methods": () => ({ body: METHODS }),
      "POST /api/v1/spectra/inspect": () => ({ body: inspection({
        validation: { ok: false, errors: ["Missing required column(s): wavelength_nm."], warnings: [], n_rows: null },
        preview: [], units: null, preparation: null, reference_library: null, alignment: null }) }),
    });
    const user = userEvent.setup();
    renderApp("/analyse/spectrum");
    await upload(user);
    expect(await screen.findByText("Missing required column(s): wavelength_nm.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Compare with references" })).not.toBeInTheDocument();
  });

  it("explains a missing reference library", async () => {
    mockApi({
      "GET /api/v1/methods": () => ({ body: METHODS }),
      "POST /api/v1/spectra/inspect": () => ({ body: inspection({
        reference_library: { available: false, message: "The USGS Spectral Library archive was not found.", n_references: null },
        alignment: null }) }),
    });
    const user = userEvent.setup();
    renderApp("/analyse/spectrum");
    await upload(user);
    expect(await screen.findByText("Reference library unavailable")).toBeInTheDocument();
    expect(screen.getByText("The USGS Spectral Library archive was not found.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Compare with references" })).not.toBeInTheDocument();
  });

  it("blocks comparison when resampling is not possible", async () => {
    const base = inspection();
    mockApi({
      "GET /api/v1/methods": () => ({ body: METHODS }),
      "POST /api/v1/spectra/inspect": () => ({ body: inspection({ alignment: { ...base.alignment!, blocked: true,
        resampling_consent_required: false, blocking_reason: "Only 4 of your measured points lie inside the reference range." } }) }),
    });
    const user = userEvent.setup();
    renderApp("/analyse/spectrum");
    await upload(user);
    expect(await screen.findByText(/Only 4 of your measured points/)).toBeInTheDocument();
    expect(screen.queryByRole("checkbox", { name: /I approve resampling/ })).not.toBeInTheDocument();
    await waitFor(() => expect(compareButton()).toBeDisabled());
  });
});
