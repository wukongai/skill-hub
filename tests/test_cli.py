from skillhub.cli import build_parser, main


def test_hub_command_surface_only():
    parser = build_parser()
    choices = next(action for action in parser._actions if action.dest == "cmd").choices
    for command in ("list", "apply", "doctor", "doctor-install", "doctor-global", "diff", "status", "forget", "serve", "recommend-install", "install-plan", "install", "verify", "undo", "inventory", "report"):
        assert command in choices
    for command in ("decide", "create", "lint-skill", "doctor-skill", "audit", "evaluate", "evolution", "release", "improve", "maintenance-history"):
        try:
            parser.parse_args([command])
        except SystemExit as exc:
            assert exc.code == 2
        else:
            raise AssertionError(f"lifecycle command still registered: {command}")


def test_list_reads_registry(tmp_path, capsys):
    root = tmp_path / "hub"
    (root / "profiles").mkdir(parents=True)
    (root / "adapters").mkdir()
    (root / "registry.yaml").write_text("skills: {}\n", encoding="utf-8")
    main(["--root", str(root), "list"])
    assert "KEY" in capsys.readouterr().out


def test_report_json_is_available_without_writing(tmp_path, capsys):
    root = tmp_path / "hub"
    (root / "profiles").mkdir(parents=True)
    (root / "adapters").mkdir()
    (root / "registry.yaml").write_text("skills: {}\n", encoding="utf-8")
    main(["--root", str(root), "report", "--json"])
    value = __import__("json").loads(capsys.readouterr().out)
    assert value["schema_version"] == "1"
    assert value["summary"]["registered_assets"] == 0
    assert not (root / ".skillhub").exists()
