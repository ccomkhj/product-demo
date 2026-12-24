"""The repository installs as the Claude Code plugin `product-demo` from its own marketplace."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def read_json(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def skill_front_matter(name):
    text = (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n", text, flags=re.DOTALL)
    assert match, f"skills/{name}/SKILL.md has no front matter"
    return dict(line.split(": ", 1) for line in match.group(1).splitlines())


def instruction_docs():
    return [*ROOT.glob("skills/*/SKILL.md"), *ROOT.glob("references/**/*.md")]


def test_plugin_manifest_names_the_plugin_without_a_fixed_version():
    manifest = read_json(".claude-plugin/plugin.json")

    assert manifest["name"] == "product-demo"
    assert "version" not in manifest


def test_marketplace_offers_the_plugin_from_this_repository():
    marketplace = read_json(".claude-plugin/marketplace.json")

    [plugin] = [entry for entry in marketplace["plugins"] if entry["name"] == "product-demo"]
    assert plugin["source"] == "./"
    assert "version" not in plugin


def test_run_skill_replaces_the_root_skill():
    assert skill_front_matter("run")["name"] == "run"
    assert not (ROOT / "SKILL.md").exists()


def test_postprocessing_skill_runs_the_post_processing_script_from_the_plugin_root():
    assert skill_front_matter("postprocessing")["name"] == "postprocessing"
    text = (ROOT / "skills/postprocessing/SKILL.md").read_text(encoding="utf-8")
    assert (
        "uv run --project ${CLAUDE_PLUGIN_ROOT} python ${CLAUDE_PLUGIN_ROOT}/scripts/postprocess.py"
    ) in text
    assert "${CLAUDE_PLUGIN_ROOT}/references/post-recipe.md" in text


def test_configure_flag_and_setup_skill_share_one_set_of_instructions():
    assert skill_front_matter("setup")["name"] == "setup"
    run = (ROOT / "skills/run/SKILL.md").read_text(encoding="utf-8")
    assert "${CLAUDE_PLUGIN_ROOT}/skills/setup/SKILL.md" in run
    assert not (ROOT / "references/configure.md").exists()


def test_report_skill_builds_on_the_shipped_stage_page_and_hands_over_to_run():
    assert skill_front_matter("report")["name"] == "report"
    text = (ROOT / "skills/report/SKILL.md").read_text(encoding="utf-8")
    for shipped in (
        "assets/stage-page.html",
        "references/stage-page.md",
        "assets/stage-page-3d.html",
        "references/stage-3d.md",
        "scripts/stage_page.py",
        "scripts/tour.py",
        "references/pr-report.md",
        "references/demo-spec.md",
        "skills/run/SKILL.md",
    ):
        assert "${CLAUDE_PLUGIN_ROOT}/" + shipped in text, shipped
        assert (ROOT / shipped).is_file(), shipped
    rules = (ROOT / "references/stage-page.md").read_text(encoding="utf-8")
    assert "${CLAUDE_PLUGIN_ROOT}/assets/stage-check.js" in rules
    assert (ROOT / "assets/stage-check.js").is_file()


def test_loom_skill_uploads_through_the_recording_browser():
    assert skill_front_matter("loom")["name"] == "loom"
    text = (ROOT / "skills/loom/SKILL.md").read_text(encoding="utf-8")
    assert "upload_file" in text
    assert "https://www.loom.com/share/" in text


def test_stage_page_rules_name_every_rule_the_stage_check_reports():
    check = (ROOT / "assets/stage-check.js").read_text(encoding="utf-8")
    rules = (ROOT / "references/stage-page.md").read_text(encoding="utf-8")

    reported = set(re.findall(r'add\("([a-z-]+)"', check)) | set(
        re.findall(r'rule: "([a-z-]+)"', check)
    )
    assert reported
    for rule in reported:
        assert f"`{rule}`" in rules, rule


def test_instructions_refer_to_the_plugin_root_not_a_placeholder():
    for doc in instruction_docs():
        assert "<skill dir>" not in doc.read_text(encoding="utf-8"), doc
    assert "--project ${CLAUDE_PLUGIN_ROOT}" in (ROOT / "skills/run/SKILL.md").read_text(
        encoding="utf-8"
    )


@pytest.mark.skipif(shutil.which("claude") is None, reason="claude CLI not installed")
def test_claude_plugin_validate_passes():
    result = subprocess.run(
        ["claude", "plugin", "validate", str(ROOT)], capture_output=True, text=True, timeout=120
    )

    assert result.returncode == 0, result.stdout + result.stderr
