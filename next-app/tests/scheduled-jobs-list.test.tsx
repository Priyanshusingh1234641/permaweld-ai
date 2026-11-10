import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { ScheduledJobsList } from "@/components/automation/scheduled-jobs-list";
import * as settingsApi from "@/lib/api/settings";
import { ApiError } from "@/lib/api/client";
import type { AutomationJobConfig, JobSchedule, SchedulerJobEntry } from "@/types/settings";

// Phase 64 — the Automation Center's new pause/resume toggle and manual
// "Run Now" button. Both are consequential and both require an explicit
// confirm dialog before the backend call is made — these tests prove the
// dialog gate itself (no API call until confirmed) and that confirming
// calls the real, specific Express route for that exact job key.

function makeJob(overrides: Partial<SchedulerJobEntry> = {}): SchedulerJobEntry {
  return {
    key: "snapshot",
    label: "Daily Snapshot",
    schedule: "0 2 * * *",
    status: { lastRun: "2026-10-01T02:00:00Z", lastResult: "success" },
    ...overrides,
  };
}

function makeConfig(enabled = true): AutomationJobConfig {
  return { enabled, updated_at: null, updated_by: null };
}

function makeSchedule(overrides: Partial<JobSchedule> = {}): JobSchedule {
  return { jobKey: "snapshot", defaultCron: "0 7 * * *", overrideCron: null, effectiveCron: "0 7 * * *", ...overrides };
}

describe("ScheduledJobsList", () => {
  beforeEach(() => {
    vi.spyOn(settingsApi, "runScheduledJobByKey").mockResolvedValue({ status: "ok" });
    vi.spyOn(settingsApi, "setAutomationConfig").mockResolvedValue({ job_key: "snapshot", enabled: false });
    vi.spyOn(settingsApi, "setScheduleOverride").mockResolvedValue({ status: "ok", restartRequired: true });
    vi.spyOn(settingsApi, "clearScheduleOverride").mockResolvedValue({ status: "ok", restartRequired: true });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("never calls run-now until the confirm dialog is accepted", async () => {
    const user = userEvent.setup();
    renderWithQueryClient(<ScheduledJobsList jobs={[makeJob()]} config={{ snapshot: makeConfig(true) }} />);

    await user.click(screen.getByRole("button", { name: /run now/i }));
    expect(screen.getByText(/Run "Daily Snapshot" now\?/i)).toBeInTheDocument();
    expect(settingsApi.runScheduledJobByKey).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: /confirm run now/i }));
    await waitFor(() => expect(settingsApi.runScheduledJobByKey).toHaveBeenCalled());
    expect(vi.mocked(settingsApi.runScheduledJobByKey).mock.calls[0][0]).toBe("snapshot");
  });

  it("disables run-now for a job that is currently paused", () => {
    renderWithQueryClient(<ScheduledJobsList jobs={[makeJob()]} config={{ snapshot: makeConfig(false) }} />);
    expect(screen.getByRole("button", { name: /run now/i })).toBeDisabled();
    expect(screen.getByText("Paused")).toBeInTheDocument();
  });

  it("never calls the config endpoint until the pause confirm dialog is accepted", async () => {
    const user = userEvent.setup();
    renderWithQueryClient(<ScheduledJobsList jobs={[makeJob()]} config={{ snapshot: makeConfig(true) }} />);

    await user.click(screen.getByRole("switch"));
    expect(screen.getByText(/Pause "Daily Snapshot"\?/i)).toBeInTheDocument();
    expect(settingsApi.setAutomationConfig).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: /confirm pause/i }));
    await waitFor(() => expect(settingsApi.setAutomationConfig).toHaveBeenCalledWith("snapshot", false));
  });

  it("offers resume wording and a true argument when the job is already paused", async () => {
    const user = userEvent.setup();
    renderWithQueryClient(<ScheduledJobsList jobs={[makeJob()]} config={{ snapshot: makeConfig(false) }} />);

    await user.click(screen.getByRole("switch"));
    expect(screen.getByText(/Resume "Daily Snapshot"\?/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /confirm resume/i }));
    await waitFor(() => expect(settingsApi.setAutomationConfig).toHaveBeenCalledWith("snapshot", true));
  });

  it("defaults to enabled (fail-open) when no config entry exists for a job yet", () => {
    renderWithQueryClient(<ScheduledJobsList jobs={[makeJob()]} config={{}} />);
    expect(screen.getByRole("button", { name: /run now/i })).not.toBeDisabled();
    expect(screen.queryByText("Paused")).not.toBeInTheDocument();
  });

  it("renders a run history entry when the job status carries one", async () => {
    const user = userEvent.setup();
    const job = makeJob({
      status: {
        lastRun: "2026-10-01T02:00:00Z",
        lastResult: "success",
        history: [{ startedAt: "2026-10-01T02:00:00Z", result: "success" }],
      },
    });
    renderWithQueryClient(<ScheduledJobsList jobs={[job]} config={{ snapshot: makeConfig(true) }} />);

    const historyToggle = screen.getByRole("button", { name: /run history \(1\)/i });
    await user.click(historyToggle);
    expect(screen.getAllByText("success").length).toBeGreaterThan(0);
  });

  // MASTER TASK v4, Phase 8 — centralized schedule-time config.
  it("disables edit schedule when no schedule info is supplied for the job", () => {
    renderWithQueryClient(<ScheduledJobsList jobs={[makeJob()]} config={{ snapshot: makeConfig(true) }} />);
    expect(screen.getByRole("button", { name: /edit schedule/i })).toBeDisabled();
  });

  it("disables edit schedule for dataIngestion even when schedule info is supplied (viewer only, real override lives elsewhere)", () => {
    const job = makeJob({ key: "dataIngestion", label: "Data Ingestion" });
    renderWithQueryClient(
      <ScheduledJobsList jobs={[job]} config={{ dataIngestion: makeConfig(true) }} schedules={[makeSchedule({ jobKey: "dataIngestion" })]} />
    );
    expect(screen.getByRole("button", { name: /edit schedule/i })).toBeDisabled();
  });

  it("saving a new cron expression calls setScheduleOverride with the exact job key and value, only after save is clicked", async () => {
    const user = userEvent.setup();
    renderWithQueryClient(
      <ScheduledJobsList jobs={[makeJob()]} config={{ snapshot: makeConfig(true) }} schedules={[makeSchedule()]} />
    );

    await user.click(screen.getByRole("button", { name: /edit schedule/i }));
    expect(screen.getByText(/Edit schedule for "Daily Snapshot"/i)).toBeInTheDocument();
    expect(settingsApi.setScheduleOverride).not.toHaveBeenCalled();

    const input = screen.getByDisplayValue("0 7 * * *");
    await user.clear(input);
    await user.type(input, "0 9 * * *");
    await user.click(screen.getByRole("button", { name: /save schedule/i }));

    await waitFor(() => expect(settingsApi.setScheduleOverride).toHaveBeenCalledWith("snapshot", "0 9 * * *"));
  });

  it("shows a Custom badge and a reset-to-default option when an override is already set", async () => {
    const user = userEvent.setup();
    renderWithQueryClient(
      <ScheduledJobsList
        jobs={[makeJob()]}
        config={{ snapshot: makeConfig(true) }}
        schedules={[makeSchedule({ overrideCron: "0 9 * * *", effectiveCron: "0 9 * * *" })]}
      />
    );

    expect(screen.getByText("Custom")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /edit schedule/i }));
    await user.click(screen.getByRole("button", { name: /reset to default/i }));

    // mutate()/mutateAsync() calls an unwrapped mutationFn with a second
    // context-object argument, so this checks the first argument directly
    // rather than toHaveBeenCalledWith (React Query v5 calling convention).
    await waitFor(() => expect(settingsApi.clearScheduleOverride).toHaveBeenCalled());
    expect(vi.mocked(settingsApi.clearScheduleOverride).mock.calls[0][0]).toBe("snapshot");
  });

  it("a failed save surfaces the error message instead of closing the dialog silently", async () => {
    vi.spyOn(settingsApi, "setScheduleOverride").mockRejectedValue(new ApiError(400, { error: "not a valid cron expression" }));
    const user = userEvent.setup();
    renderWithQueryClient(
      <ScheduledJobsList jobs={[makeJob()]} config={{ snapshot: makeConfig(true) }} schedules={[makeSchedule()]} />
    );

    await user.click(screen.getByRole("button", { name: /edit schedule/i }));
    await user.click(screen.getByRole("button", { name: /save schedule/i }));

    await waitFor(() => expect(screen.getByText(/not a valid cron expression/i)).toBeInTheDocument());
    expect(screen.getByText(/Edit schedule for "Daily Snapshot"/i)).toBeInTheDocument();
  });
});
