"""Parsing REAPER's plugin lists."""

from pathlib import Path

import pytest

from reamix import paths, plugins


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Pro-Q 3 (FabFilter)", ("Pro-Q 3", "FabFilter")),
        ("FabFilter Pro-C 2 (Mono) (FabFilter)", ("FabFilter Pro-C 2 (Mono)", "FabFilter")),
        ("Kontakt 8 (Native Instruments) (64 out)", ("Kontakt 8", "Native Instruments")),
        ("ISOL8 (TBProAudio) (4->10ch)", ("ISOL8", "TBProAudio")),
        ("UADx SSL E Channel Strip (Universal Audio (UADx))", ("UADx SSL E Channel Strip", "Universal Audio (UADx)")),
        ("Spectropaint Synthesis", ("Spectropaint Synthesis", "")),
    ],
)
def test_split_name(text, expected):
    assert plugins._split_name(text) == expected


def test_cache_key_matches_reaper_naming():
    assert plugins.cache_key("FabFilter Pro-C 2 (Mono).vst") == "FabFilter_Pro_C_2__Mono_.vst"
    assert plugins.cache_key("WaveShell1-VST3 17.1.vst3") == "WaveShell1_VST3_17.1.vst3"


@pytest.fixture
def reaper_dir(tmp_path, monkeypatch):
    (tmp_path / "reaper-vstplugins_arm64.ini").write_text(
        "[vstcache]\n"
        "reaeq.vst.dylib=00EE,1919247729,ReaEQ (Cockos)\n"
        "FabFilter_Pro_Q_3.vst=00F0,1179726899,FabFilter Pro-Q 3 (FabFilter)\n"
        "FabFilter_Pro_Q_3.vst3=00F0,756089518{72C4,Pro-Q 3 (FabFilter)\n"
        "Gone.vst3=00F0,1{AA,Gone (Nobody)\n"
        "Shell.vst3=00E1,0,<SHELL>\n"
        "Broken.vst=0082\n"
        "Kontakt_8.vst3=00B0,952745140{5653,Kontakt 8 (Native Instruments) (64 out)!!!VSTi\n",
        encoding="utf-8",
    )
    (tmp_path / "reaper-auplugins_arm64.ini").write_text(
        "[auplugins]\nFabFilter: Pro-Q 3=<!inst>\nApple: AUDelay=<!inst>\n",
        encoding="utf-8",
    )
    (tmp_path / "reaper-jsfx.ini").write_text(
        'VERSION 1\nNAME analysis/loudness_meter "JS: Loudness Meter Peak/RMS/LUFS (Cockos)"\n',
        encoding="utf-8",
    )
    (tmp_path / "reaper-fxtags.ini").write_text(
        "[category]\nFabFilter_Pro_Q_3.vst3=EQ\nreaeq.vst.dylib=EQ\nApple: AUDelay=Delay\n[developer]\nreaeq.vst.dylib=Cockos\n",
        encoding="utf-8",
    )
    (tmp_path / "reaper-recentfx.ini").write_text(
        "[Recent]\nNb=2\nType0=3\nName0=/Library/Audio/Plug-Ins/VST3/FabFilter Pro-Q 3.vst3<756089518{72C4\n"
        "Type1=3\nName1=/Applications/REAPER.app/Contents/Plugins/FX/reaeq.vst.dylib<1919247729\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(paths, "REAPER", tmp_path)
    monkeypatch.setattr(plugins, "_on_disk", lambda: {"FabFilter_Pro_Q_3.vst", "FabFilter_Pro_Q_3.vst3", "Kontakt_8.vst3", "New.vst3"})
    return tmp_path


def test_scan_merges_formats_and_drops_missing(reaper_dir):
    found, summary = plugins.scan()
    by_name = {p.name: p for p in found}
    assert set(by_name) == {"ReaEQ", "Pro-Q 3", "Kontakt 8", "AUDelay", "Loudness Meter Peak/RMS/LUFS"}

    proq = by_name["Pro-Q 3"]
    assert proq.formats == ["VST3", "VST", "AU"]
    assert (proq.add, proq.category, proq.recent) == ("VST3:Pro-Q 3 (FabFilter)", "EQ", 0)
    assert by_name["ReaEQ"].add == "VST:ReaEQ (Cockos)" and by_name["ReaEQ"].recent == 1
    assert by_name["Kontakt 8"].instrument
    assert by_name["Loudness Meter Peak/RMS/LUFS"].add == "JS:analysis/loudness_meter"
    assert summary == {"plugins": 5, "missing": ["Gone.vst3"], "unscanned": ["New.vst3"]}


def test_find_hides_instruments_and_puts_recent_first(reaper_dir, tmp_path):
    found, _ = plugins.scan()
    catalog = tmp_path / "catalog" / "plugins.tsv"
    plugins.save(found, catalog)
    rows = plugins.load(catalog)
    assert [r["name"] for r in plugins.find(rows, ["eq"])] == ["Pro-Q 3", "ReaEQ"]
    assert plugins.find(rows, ["kontakt"]) == []
    assert [r["name"] for r in plugins.find(rows, ["kontakt"], instruments=True)] == ["Kontakt 8"]
    assert plugins.line(rows[0]).startswith(("* ", "  "))


# ── Windows ──────────────────────────────────────────────────────────────────


@pytest.fixture
def windows(tmp_path, monkeypatch):
    """A Windows machine in tmp_path: Program Files, Common Files, the user's AppData\\Local, REAPER's
    resource folder (AppData\\Roaming\\REAPER). Returns the folder that holds them all."""
    machine = tmp_path / "C"
    folders = {
        "PROGRAMFILES": machine / "Program Files",
        "COMMONPROGRAMFILES": machine / "Program Files" / "Common Files",
        "LOCALAPPDATA": machine / "Users" / "someone" / "AppData" / "Local",
    }
    for name, folder in folders.items():
        folder.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(name, str(folder))
    for name in ("PROGRAMW6432", "PROGRAMFILES(X86)", "CLAP_PATH"):
        monkeypatch.delenv(name, raising=False)
    reaper = machine / "Users" / "someone" / "AppData" / "Roaming" / "REAPER"
    reaper.mkdir(parents=True)
    monkeypatch.setattr(paths, "REAPER", reaper)
    monkeypatch.setattr(plugins.compat, "WINDOWS", True)
    return machine


def touch(path, data=b"MZ"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def test_windows_plugin_folders_and_files_on_disk(windows, monkeypatch):
    common = windows / "Program Files" / "Common Files"
    local = windows / "Users" / "someone" / "AppData" / "Local" / "Programs" / "Common"
    reaper = paths.REAPER
    # VST3: a bundle (the code is inside, under Contents\x86_64-win) and an older single-file plugin.
    touch(common / "VST3" / "FabFilter" / "FabFilter Pro-Q 3.vst3" / "Contents" / "x86_64-win" / "FabFilter Pro-Q 3.vst3")
    touch(common / "VST3" / "Old Single.vst3")
    touch(local / "VST3" / "Mine.vst3")
    touch(common / "CLAP" / "Surge XT.clap")
    touch(local / "CLAP" / "Vendor" / "Synth.clap")
    touch(windows / "Extra CLAP" / "Extra.clap")
    monkeypatch.setenv("CLAP_PATH", str(windows / "Extra CLAP"))
    # VST2: folders set in REAPER's preferences; any .dll there, in any case, with subfolders.
    touch(common / "VST2" / "Valhalla" / "ValhallaRoom_x64.dll")
    touch(windows / "VSTPlugins" / "FabFilter Pro-Q 3.dll")
    touch(windows / "VSTPlugins" / "Upper.DLL")
    touch(windows / "VSTPlugins" / "readme.txt")
    touch(windows / "VST32" / "Old32.dll")
    touch(windows / "Program Files" / "Steinberg" / "VSTPlugins" / "Default.dll")  # a usual folder, in reaper.ini or not
    touch(windows / "Elsewhere" / "Ignored.dll")
    (reaper / "reaper.ini").write_text(
        "[REAPER]\n"
        f"vstpath64=%COMMONPROGRAMFILES%/VST2;{windows / 'VSTPlugins'};\n"
        f"vstpath={windows / 'VST32'}\n"
        "lastproject=whatever\n"
        f"[other]\nvstpath64={windows / 'Elsewhere'}\n",
        encoding="utf-8",
    )
    # REAPER's own plugins: the install's Plugins\FX and UserPlugins\FX of the resource folder;
    # UserPlugins itself holds extensions (SWS), not plugins.
    touch(windows / "Program Files" / "REAPER (x64)" / "Plugins" / "FX" / "reaeq.dll")
    touch(reaper / "UserPlugins" / "FX" / "Mine2.dll")
    touch(reaper / "UserPlugins" / "reaper_sws-x64.dll")
    # A macOS bundle means nothing on Windows.
    touch(common / "VST3" / "Mac Only.vst")

    program_files = windows / "Program Files"
    assert plugins.vst3_folders() == [
        common / "VST3", local / "VST3", program_files / "VSTPlugins", program_files / "Steinberg" / "VSTPlugins",
        common / "VST2", common / "Steinberg" / "VST2", windows / "VSTPlugins", windows / "VST32",
    ]
    assert plugins._on_disk() == {
        "FabFilter_Pro_Q_3.vst3", "Old_Single.vst3", "Mine.vst3", "Surge_XT.clap", "Synth.clap", "Extra.clap",
        "ValhallaRoom_x64.dll", "FabFilter_Pro_Q_3.dll", "Upper.DLL", "Old32.dll", "Default.dll", "reaeq.dll", "Mine2.dll",
    }


def test_mac_plugin_folders_stay_as_they_were(monkeypatch):
    monkeypatch.setattr(plugins.compat, "WINDOWS", False)
    home = Path.home() / "Library" / "Audio" / "Plug-Ins"
    assert plugins.plugin_folders() == [Path("/Library/Audio/Plug-Ins") / k for k in ("VST", "VST3", "CLAP")] + [home / k for k in ("VST", "VST3", "CLAP")]
    assert plugins.vst3_folders() == [Path("/Library/Audio/Plug-Ins/VST3"), home / "VST3"]


def test_windows_catalog(windows, monkeypatch):
    reaper = paths.REAPER
    (reaper / "reaper-vstplugins64.ini").write_text(
        "[vstcache]\n"
        # REAPER's own plugins are .dll files on Windows; they are not in any plugin folder.
        "reaeq.dll=00EE,1919247729,ReaEQ (Cockos)\n"
        "FabFilter_Pro_Q_3.dll=00F0,1179726899,FabFilter Pro-Q 3 (FabFilter)\n"
        "FabFilter_Pro_Q_3.vst3=00F0,756089518{72C4,Pro-Q 3 (FabFilter)\n"
        "Gone.dll=00F0,1,Gone (Nobody)\n"
        # A helper library next to a plugin: REAPER looked at it and found no plugin.
        "fftw3.dll=0082\n",
        encoding="utf-8",
    )
    (reaper / "reaper-clap-win64.ini").write_text(
        "[Surge_XT.clap]\n_=00AA\norg.surge-synth-team.surge-xt=1|Surge XT (Surge Synth Team)\n",
        encoding="utf-8",
    )
    (reaper / "reaper-jsfx.ini").write_text('NAME "analysis\\loudness_meter" "JS: Loudness Meter (Cockos)"\n', encoding="utf-8")
    (reaper / "reaper-recentfx.ini").write_text(
        "[Recent]\nName0=C:\\Program Files\\Common Files\\VST3\\FabFilter Pro-Q 3.vst3<756089518{72C4\n"
        "Name1=C:\\Program Files\\REAPER (x64)\\Plugins\\FX\\reaeq.dll<1919247729\n"
        "Name2=\\\\studio\\plugins\\Surge XT.clap\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(plugins, "_on_disk", lambda: {"FabFilter_Pro_Q_3.dll", "FabFilter_Pro_Q_3.vst3", "Surge_XT.clap", "fftw3.dll", "New.dll"})
    found, summary = plugins.scan()
    by_name = {p.name: p for p in found}
    assert set(by_name) == {"ReaEQ", "Pro-Q 3", "Surge XT", "Loudness Meter"}
    assert by_name["Pro-Q 3"].formats == ["VST3", "VST"] and by_name["Pro-Q 3"].recent == 0
    assert by_name["ReaEQ"].add == "VST:ReaEQ (Cockos)" and by_name["ReaEQ"].recent == 1
    assert by_name["Surge XT"].instrument and by_name["Surge XT"].recent == 2
    assert by_name["Loudness Meter"].category == "analysis"
    # No AU on Windows; a helper .dll REAPER knows about is not "unscanned".
    assert summary == {"plugins": 4, "missing": ["Gone.dll"], "unscanned": ["New.dll"]}


def test_file_name_of_either_system():
    assert plugins.file_name("/Library/Audio/Plug-Ins/VST3/A B.vst3") == "A B.vst3"
    assert plugins.file_name("C:\\Program Files\\Common Files\\VST3\\A B.vst3") == "A B.vst3"
    assert plugins.file_name("C:/Program Files/VSTPlugins/x.dll") == "x.dll"
    assert plugins.file_name("\\\\studio\\plugins\\Surge XT.clap") == "Surge XT.clap"
    assert plugins.builtin("reaeq.vst.dylib", "Cockos") and plugins.builtin("reaeq.dll", "Cockos")
    assert not plugins.builtin("Serum_x64.dll", "Xfer Records") and not plugins.builtin("ReaPlugs.vst3", "Cockos")
