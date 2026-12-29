from pathlib import Path


WORKFLOW = Path(".github/workflows/send-channel.yml")


def test_hosted_repo_can_disable_the_internal_schedule_without_breaking_forks() -> None:
    workflow = WORKFLOW.read_text(encoding="utf-8")
    schedule = workflow.index("  schedule:")
    permissions = workflow.index("permissions:")
    schedule_block = workflow[schedule:permissions]
    job = workflow.index("  send-channel:")
    steps = workflow.index("    steps:")
    job_header = workflow[job:steps]

    assert "cron: '17 7 * * 1-5'" in schedule_block
    assert "timezone: Europe/Zurich" in schedule_block
    assert (
        "if: ${{ github.event_name != 'schedule' || "
        "vars.DISABLE_GITHUB_SCHEDULE != 'true' }}"
    ) in job_header


def test_live_payload_validation_runs_in_dry_run_mode_before_the_lock() -> None:
    workflow = WORKFLOW.read_text(encoding="utf-8")
    restore = workflow.index("- name: Restore the newest current-week menu snapshot")
    prepare = workflow.index("- name: Prepare the current-week menu snapshot")
    validation = workflow.index("- name: Validate the live payload before acquiring the lock")
    save = workflow.index("- name: Save the current-week menu snapshot")
    lock = workflow.index("- name: Check the per-day delivery lock")
    validation_block = workflow[validation:lock]

    assert restore < prepare < validation < save < lock
    assert "if: steps.snapshot.outputs.ready == 'true'" in validation_block
    assert "DELIVERY_MODE: dry-run" in validation_block
    assert "MENU_SNAPSHOT_PATH: menu-cache/current-week.html" in validation_block


def test_holiday_skip_bypasses_all_live_delivery_steps() -> None:
    workflow = WORKFLOW.read_text(encoding="utf-8")
    steps = {block.splitlines()[0]: block for block in workflow.split("      - name: ")[1:]}
    assert "id: snapshot" in steps["Prepare the current-week menu snapshot"]
    assert "if: steps.snapshot.outputs.ready == 'false'" in steps["Record holiday skip"]
    for name in (
        "Validate the live payload before acquiring the lock",
        "Save the current-week menu snapshot",
        "Check the per-day delivery lock",
        "Create the per-day delivery marker",
        "Acquire the per-day delivery lock",
    ):
        assert "if: steps.snapshot.outputs.ready == 'true'" in steps[name]
    assert (
        "if: env.DELIVERY_MODE == 'dry-run' || steps.snapshot.outputs.ready == 'true'"
        in steps["Send channel menu"]
    )


def test_live_delivery_uses_a_daily_cache_key_and_the_validated_snapshot() -> None:
    workflow = WORKFLOW.read_text(encoding="utf-8")
    send = workflow.index("- name: Send channel menu")
    send_block = workflow[send:]

    assert "uses: actions/cache/restore@v6" in workflow
    assert "uses: actions/cache/save@v6" in workflow
    assert "menu-snapshot-${{ steps.delivery-date.outputs.week_key }}-${{ steps.delivery-date.outputs.date }}" in workflow
    assert "restore-keys:" in workflow
    assert "MENU_SNAPSHOT_PATH: ${{ (github.event_name == 'schedule' || inputs.delivery_mode == 'live')" in send_block
