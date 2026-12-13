"""Apply the reviewable VERTEX UI patch to pristine upstream sources."""
import argparse
import json
import re
import struct
from pathlib import Path

GREEN = '#70BF37'
TRIANGLE = (Path(__file__).parent / 'reference/vertex-triangle.svg').read_text(encoding='utf-8')


def native_app(root):
    root = Path(root)
    changed = []
    def write(name, text):
        (root / name).write_text(text, encoding='utf-8');changed.append(name)
    name = 'src/slic3r/GUI/MainFrame.cpp'
    text = (root / name).read_text(encoding='utf-8')
    text = text.replace('#include <wx/filename.h>', '#include <wx/filename.h>\n#include <wx/stdpaths.h>')
    text = text.replace('namespace GUI {', '''namespace GUI {
static void run_vertex_launcher(const wxString& arguments) {
#ifdef _WIN32
    wxFileName launcher(wxStandardPaths::Get().GetExecutablePath());
    launcher.RemoveLastDir();launcher.SetFullName("VERTEX-SLICER.exe");
    wxExecute("\\\"" + launcher.GetFullPath() + "\\\" " + arguments, wxEXEC_ASYNC);
#endif
}
''', 1)
    text = text.replace('m_printables_webview = new PrintablesWebViewPanel(m_tabpanel);',
                        'run_vertex_launcher("--start-viewer");\n    m_printables_webview = new PrintablesWebViewPanel(m_tabpanel);')
    text = text.replace('const wxString text(L"Printables");', 'const wxString text(L"Visor en vivo");')
    text = text.replace('std::string build_id = SLIC3R_BUILD_ID;', 'std::string build_id = SLIC3R_BUILD_ID;\n    boost::replace_all(build_id, "+UNKNOWN", "");')
    text = text.replace('title += wxString(build_id);', 'title += "VERTEX 3D PRINTERS | " + wxString(build_id);')
    text = text.replace('wxMenu* helpMenu = new wxMenu();', '''wxMenu* helpMenu = new wxMenu();
    append_menu_item(helpMenu, wxID_ANY, "Buscar actualizaciones de VERTEX SLICER...", "", [](wxCommandEvent&) { run_vertex_launcher("--check-updates"); });
    append_menu_item(helpMenu, wxID_ANY, "Actualizar firmware por USB...", "", [](wxCommandEvent&) { wxGetApp().mainframe->show_printables_tab("http://127.0.0.1:8765/?firmware=1"); });
    helpMenu->AppendSeparator();''', 1)
    text = text.replace('https://www.prusa3d.com/slicerweb', 'https://github.com/Vertex3dPrinters')
    text = text.replace('_L("Prusa 3D &Drivers")', 'wxString("Firmware VERTEX en GitHub")')
    text = text.replace('https://www.prusa3d.com/downloads', 'https://github.com/Vertex3dPrinters/VERTEX-XL-L-Firmware/releases')
    text = text.replace('https://github.com/prusa3d/PrusaSlicer/releases', 'https://github.com/Vertex3dPrinters/VERTEX-XL-L-Firmware/releases')
    text = text.replace('void MainFrame::show_printables_tab(const std::string& url)\n{', 'void MainFrame::show_printables_tab(const std::string& url)\n{\n    if (url == "http://127.0.0.1:8765/?firmware=1") {\n        if (m_printables_webview_added) {\n            m_tabpanel->SetSelection(m_tabpanel->FindPage(m_printables_webview));\n            m_printables_webview->run_script("window.dispatchEvent(new Event(\'vertex-firmware\'))");\n        }\n        return;\n    }')
    write(name, text)
    name = 'src/slic3r/GUI/WebViewPanel.cpp'
    text = (root / name).read_text(encoding='utf-8')
    old = 'WebViewPanel(parent, GUI::from_u8(Utils::ServiceConfig::instance().printables_url()), { "ExternalApp" }, "other_loading", "other_error", false)'
    if old not in text: raise ValueError('Upstream changed: viewer constructor')
    text = text.replace(old, 'WebViewPanel(parent, "http://127.0.0.1:8765/", {}, "other_loading", "vertex_viewer_error", false)')
    start = text.index('PrintablesWebViewPanel::PrintablesWebViewPanel(')
    opening = text.index('{  ', text.index('\n{', start))
    text = text[:opening+1] + '''
    Bind(wxEVT_WEBVIEW_NEWWINDOW, [](wxWebViewEvent& event) {
        if (event.GetURL().StartsWith("http://127.0.0.1:8765/slicer.html")) wxGetApp().mainframe->select_tab(size_t(0));
        event.Veto();
    });
''' + text[opening+1:]
    def body(signature, next_signature, replacement):
        nonlocal text
        start=text.index(signature);opening=text.index('{',start);end=text.index(next_signature,opening)
        text=text[:opening]+'{\n'+replacement+'\n}\n\n'+text[end:]
    body('wxString PrintablesWebViewPanel::get_default_url()', 'void PrintablesWebViewPanel::on_loaded', '    return "http://127.0.0.1:8765/";')
    body('void PrintablesWebViewPanel::after_on_show', 'void PrintablesWebViewPanel::logout', '    // Preserve the live scene when switching tabs.')
    body('void PrintablesWebViewPanel::logout', 'void PrintablesWebViewPanel::login', '')
    body('void PrintablesWebViewPanel::login', 'void PrintablesWebViewPanel::load_default_url', '')
    body('void PrintablesWebViewPanel::load_default_url()', 'void PrintablesWebViewPanel::load_url_with_auth', '    if (m_browser) load_url(get_default_url());')
    body('void PrintablesWebViewPanel::on_script_message', 'void PrintablesWebViewPanel::sys_color_changed', '    // No native command bridge is exposed to the local viewer.')
    body('void PrintablesWebViewPanel::define_css()', 'void PrintablesWebViewPanel::show_download_notification', '')
    text = text.replace('void PrintablesWebViewPanel::on_navigation_request(wxWebViewEvent &evt)\n{', '''void PrintablesWebViewPanel::on_navigation_request(wxWebViewEvent &evt)
{
    if (evt.GetURL().StartsWith("http://127.0.0.1:8765/slicer.html")) {
        evt.Veto();wxGetApp().mainframe->select_tab(size_t(0));return;
    }''')
    write(name, text)
    name = 'src/libslic3r/Utils/DirectoriesUtils.cpp'
    text = (root / name).read_text(encoding='utf-8')
    old = 'boost::filesystem::path(config_dir) / SLIC3R_APP_FULL_NAME'
    if old not in text: raise ValueError('Upstream changed: application data directory')
    write(name, text.replace(old, 'boost::filesystem::path(config_dir) / "VERTEXSlicer"'))
    name = 'src/slic3r/GUI/GUI_App.cpp'
    text = (root / name).read_text(encoding='utf-8').replace('return SLIC3R_APP_KEY + suffix;', 'return std::string("VERTEXSlicer") + suffix;')
    text = text.replace('SetAppName(SLIC3R_APP_FULL_NAME);', 'SetAppName("VERTEXSlicer");')
    write(name, text)
    (root / 'resources/web').mkdir(parents=True, exist_ok=True)
    (root / 'resources/web/vertex_viewer_error.html').write_text('<!doctype html><meta charset="utf-8"><style>body{font:16px system-ui;padding:48px}a{color:#367A1A}</style><h2>Visor en vivo</h2><p>El servicio local todavÃ­a no responde.</p><a href="http://127.0.0.1:8765/">Volver a conectar</a>', encoding='utf-8')
    changed.append('resources/web/vertex_viewer_error.html')
    return changed


def viewer_and_wizard_fixes(root):
    root = Path(root)
    changed = []
    def edit(name, old, new):
        path = root / name
        text = path.read_text(encoding='utf-8')
        if old not in text: raise ValueError('Upstream changed: ' + name)
        path.write_text(text.replace(old, new), encoding='utf-8')
        changed.append(name)
    # A single-vendor page has no multi-vendor repository to dereference or destroy twice.
    edit('src/slic3r/GUI/ConfigWizard.cpp', 'if (pageFFF || pageSLA)\n    {', 'else if (pageFFF || pageSLA)\n    {')
    edit('src/slic3r/GUI/ConfigWizard.cpp', 'get_preferred_printer_technology("PrusaResearch",', 'get_preferred_printer_technology(PresetBundle::PRUSA_BUNDLE,')
    edit('src/slic3r/GUI/ConfigWizard.cpp', 'get_preferred_printer_model("PrusaResearch",', 'get_preferred_printer_model(PresetBundle::PRUSA_BUNDLE,')
    edit('src/slic3r/GUI/GUI_App.cpp', '    get_preset_updater_wrapper()->wizard_sync(preset_bundle, app_config->orig_version(), mainframe, reason == ConfigWizard::RunReason::RR_USER, _L("Opening Configuration Wizard"));', '    // VERTEX uses its bundled catalog; the wizard must also open offline.')
    edit('src/slic3r/GUI/TopBar.hpp', '    void ShowJustMode();', '''    void ShowJustMode();
    void ShowSlicerTools(bool show) {
        if (m_search) m_search->Show(show);
        if (m_workspace_btn) m_workspace_btn->Show(show);
        Layout();
    }''')
    edit('src/slic3r/GUI/MainFrame.cpp', 'wxWindow* panel = m_tabpanel->GetCurrentPage();', '''wxWindow* panel = m_tabpanel->GetCurrentPage();
        m_tabpanel->GetTopBarItemsCtrl()->ShowSlicerTools(panel != m_printables_webview);''')
    edit('src/slic3r/GUI/WebViewPanel.cpp', '    return "http://127.0.0.1:8765/";', '''    const auto& config = wxGetApp().preset_bundle->printers.get_selected_preset().config;
    const bool is_l = config.opt_string("printer_model") == "VERTEX_L";
    return is_l ? "http://127.0.0.1:8765/?printer=L" : "http://127.0.0.1:8765/?printer=XL";''')
    edit('src/slic3r/GUI/WebViewPanel.cpp', '    // Preserve the live scene when switching tabs.', '''    if (m_browser && m_browser->GetCurrentURL() != get_default_url())
        load_url(get_default_url());''')
    return changed


def stable_topbar(root):
    path=Path(root)/'src/slic3r/GUI/TopBar.cpp'
    text=path.read_text(encoding='utf-8')
    for old in ('search_sizer->Add(m_search, 1, wxEXPAND | wxALIGN_RIGHT);',
                'right_sizer->Add(m_workspace_btn, 0, wxALIGN_CENTER_VERTICAL | wxALIGN_RIGHT | wxALL, m_btn_margin);'):
        if old not in text: raise ValueError('Upstream changed: top bar sizing')
        text=text.replace(old,old.replace('wxALIGN_RIGHT','wxALIGN_RIGHT | wxRESERVE_SPACE_EVEN_IF_HIDDEN'))
    path.write_text(text,encoding='utf-8')
    return ['src/slic3r/GUI/TopBar.cpp']


def product_catalog(root):
    root = Path(root)
    changed = []
    def edit(name, old, new):
        path = root / name
        text = path.read_text(encoding='utf-8')
        if old not in text:
            raise ValueError('Upstream changed: ' + name)
        path.write_text(text.replace(old, new), encoding='utf-8')
        changed.append(name)
    edit('src/libslic3r/PresetBundle.cpp', 'PresetBundle::PRUSA_BUNDLE = "PrusaResearch"', 'PresetBundle::PRUSA_BUNDLE = "Vertex"')
    edit('src/slic3r/GUI/WebViewPanel.cpp', '#ffa500', '#70BF37')
    edit('src/slic3r/GUI/NotificationManager.cpp', 'ImVec4(.99f, .313f, .0f, 1.0f)', 'ImVec4(.439f, .749f, .216f, 1.0f)')
    edit('src/slic3r/GUI/NotificationManager.cpp', 'backcolor.x += 0.3f;\n\t\tbackcolor.y += 0.15f;', 'backcolor.y += 0.15f;')
    path = root / 'src/slic3r/GUI/ConfigWizard.cpp'
    text = path.read_text(encoding='utf-8')
    start = text.index('    // Load the other bundles in the datadir/vendor directory')
    end = text.index('    return res;', start)
    text = text[:start] + text[end:]
    start = text.index('    // fill vendors and printers pages from Update manager')
    end = text.index('    if (only_sla_mode && installed_multivendors_repos())', start)
    text = text[:start] + '''    only_sla_mode = false;
    create_vendor_printers_page("vertex", bundles.prusa_bundle().vendor_profile, true, true);
    pages_fff.back()->is_primary_printer_page = true;

''' + text[end:]
    for line in ('index->add_page(page_login);', 'index->add_page(page_update_manager);',
                 'index->add_page(page_custom);', 'index->add_page(page_update);'):
        if line not in text:
            raise ValueError('Upstream changed wizard pages: ' + line)
        text = text.replace(line, '// VERTEX uses its bundled catalog and distribution updater.')
    text = text.replace('vendor->name.find("Prusa") != std::string::npos', 'vendor->name == "VERTEX 3D"')
    text = text.replace('p->is_config_from_archive = reason == RR_USER;', 'p->is_config_from_archive = true; // The VERTEX catalog is available locally.')
    text = text.replace('app_config->set("notify_release", page_update->version_check ? "all" : "none");',
                        'app_config->set("notify_release", "none");')
    text = text.replace('app_config->set("preset_update", page_update->preset_update ? "1" : "0");',
                        'app_config->set("preset_update", "0");')
    path.write_text(text, encoding='utf-8')
    changed.append('src/slic3r/GUI/ConfigWizard.cpp')
    return changed


def company_assets(root):
    root = Path(root)
    changed = []
    for name in ('PrusaSlicer.svg', 'PrusaSlicer-gcodeviewer.svg'):
        (root / 'resources/icons' / name).write_text(TRIANGLE, encoding='utf-8')
        changed.append('resources/icons/' + name)
    icon = (Path(__file__).resolve().parent / 'reference/vertex-round.ico').read_bytes()
    frames = {}
    for i in range(struct.unpack_from('<H', icon, 4)[0]):
        width, _, _, _, _, _, size, offset = struct.unpack_from('<BBBBHHII', icon, 6 + i * 16)
        frames[width or 256] = icon[offset:offset + size]
    for name in ('PrusaSlicer.ico', 'PrusaSlicer-gcodeviewer.ico'):
        (root / 'resources/icons' / name).write_bytes(icon)
        changed.append('resources/icons/' + name)
    for path in (root / 'resources/icons').glob('PrusaSlicer*.png'):
        size = re.search(r'_(\d+)px', path.name)
        if size:
            requested = int(size[1])
            frame = min((s for s in frames if s >= requested), default=max(frames))
            path.write_bytes(frames[frame])
            changed.append(str(path.relative_to(root)).replace('\\', '/'))
    photo = (Path(__file__).parent / "reference/VERTEX_Super_Slicer_Splash.jpg").read_bytes()
    for name in ("splashscreen.jpg", "splashscreen-gcodepreview.jpg"):
        (root / "resources/icons" / name).write_bytes(photo)
        changed.append("resources/icons/" + name)
    return changed


def brand(root):
    root = Path(root)
    marker = root / 'VERTEX-BRANDING.json'
    if marker.exists():
        raise ValueError('Branding already applied; start from pristine upstream sources.')
    changed = []
    changed.extend(product_catalog(root))
    changed.extend(native_app(root))
    changed.extend(viewer_and_wizard_fixes(root))
    changed.extend(stable_topbar(root))

    def edit(name, changes):
        path = root / name
        text = path.read_text(encoding='utf-8')
        for old, new in changes:
            if old not in text:
                raise ValueError(f'Upstream changed: {name}: {old[:65]}')
            text = text.replace(old, new)
        path.write_text(text, encoding='utf-8')
        changed.append(name)

    edit('version.inc', [
        ('set(SLIC3R_APP_NAME "PrusaSlicer")', 'set(SLIC3R_APP_NAME "VERTEX SLICER")'),
        ('set(SLIC3R_BUILD_ID "PrusaSlicer-${SLIC3R_VERSION}+UNKNOWN")', 'set(SLIC3R_BUILD_ID "VERTEX SLICER-${SLIC3R_VERSION}+UNKNOWN")')])
    edit('src/libslic3r/libslic3r.h', [('#define GCODEVIEWER_APP_NAME "PrusaSlicer G-code Viewer"', '#define GCODEVIEWER_APP_NAME "VERTEX G-code Viewer"')])
    edit('src/slic3r/GUI/ImGuiPureWrap.hpp', [
        ('{ 0.67f, 0.36f, 0.19f, 1.0f }', '{ 0.212f, 0.478f, 0.102f, 1.0f }'),
        ('{ 0.923f, 0.504f, 0.264f, 1.0f }', '{ 0.439f, 0.749f, 0.216f, 1.0f }')])
    edit('src/slic3r/GUI/Widgets/UIColors.hpp', [('0xED6B21', '0x70BF37')])
    edit('src/slic3r/GUI/UnsavedChangesDialog.cpp', [('"#ed6b21"', '"#367A1A"')])
    edit('src/slic3r/GUI/BitmapCache.cpp', [('replaces["#ED6B21"]', 'replaces["#70BF37"]')])
    edit('src/libvgcode/src/ViewerImpl.cpp', [('{ 255, 125,  56 }, // ExternalPerimeter', '{ 112, 191,  55 }, // ExternalPerimeter (VERTEX green)')])
    preferences = root / 'src/slic3r/GUI/Preferences.cpp'
    text = preferences.read_text(encoding='utf-8')
    text, count = re.subn(r'\t\tappend_enum_option<NotifyReleaseMode>\(m_optgroup_gui, "notify_release",.*?\t\t\t\}\);',
        '\t\t// Application updates are provided by the VERTEX distribution.', text, flags=re.S)
    if count != 1:
        raise ValueError('Upstream changed: native application updater preferences.')
    old = 'm_optgroup_gui->get_field("notify_release")->set_value(val, false);'
    if old not in text:
        raise ValueError('Upstream changed: native updater field initialization.')
    text = text.replace(old, 'if (auto* field = m_optgroup_gui->get_field("notify_release")) field->set_value(val, false);')
    preferences.write_text(text, encoding='utf-8')
    changed.append('src/slic3r/GUI/Preferences.cpp')
    edit('src/slic3r/GUI/GUI_App.cpp', [
        ('wxColour(237, 107, 33)', 'wxColour(112, 191, 55)'),
        ('wxColour(253, 111, 40)', 'wxColour(112, 191, 55)'),
        ('wxColour(252, 77, 1)', 'wxColour(54, 122, 26)'),
        ('wxColour(255, 181, 100)', 'wxColour(159, 220, 119)'),
        ('wxColour(203, 61, 0)', 'wxColour(54, 122, 26)'),
        ('wxColour(95, 73, 62)', 'wxColour(45, 68, 35)'),
        ('wxColour(228, 220, 216)', 'wxColour(222, 238, 212)'),
    ])
    for path in (root / 'resources/icons').glob('*.svg'):
        text = path.read_text(encoding='utf-8')
        accent = '#D94A40' if re.search(r'warning|error|alert', path.name, re.I) else GREEN
        updated = re.sub('#ed6b21', accent, text, flags=re.I)
        if updated != text:
            path.write_text(updated, encoding='utf-8')
            changed.append(str(path.relative_to(root)).replace('\\', '/'))
    changed.extend(company_assets(root))
    marker.write_text(json.dumps(dict(brand='VERTEX SLICER', green=GREEN, changed=changed), indent=2), encoding='utf-8')
    return changed


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    print(f'Branded {len(brand(parser.parse_args().source))} files.')
