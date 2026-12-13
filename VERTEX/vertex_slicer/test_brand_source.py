import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from brand_source import brand


class BrandingTest(unittest.TestCase):
    def test_identity_accents_and_core_preservation(self):
        source = Path(os.environ.get('VERTEX_UPSTREAM_SOURCE', str(Path(os.environ['LOCALAPPDATA']) / 'VERTEXBuild/source')))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in ('version.inc', 'src/libslic3r/libslic3r.h', 'src/libvgcode/src/ViewerImpl.cpp', 'src/slic3r/GUI/ImGuiPureWrap.hpp', 'src/slic3r/GUI/Widgets/UIColors.hpp',
                         'src/slic3r/GUI/UnsavedChangesDialog.cpp', 'src/slic3r/GUI/Preferences.cpp', 'src/slic3r/GUI/BitmapCache.cpp', 'src/slic3r/GUI/GUI_App.cpp',
                         'src/libslic3r/PresetBundle.cpp', 'src/slic3r/GUI/WebViewPanel.cpp', 'src/slic3r/GUI/ConfigWizard.cpp', 'src/slic3r/GUI/NotificationManager.cpp', 'src/slic3r/GUI/MainFrame.cpp', 'src/slic3r/GUI/TopBar.hpp', 'src/slic3r/GUI/TopBar.cpp', 'src/libslic3r/Utils/DirectoriesUtils.cpp'):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(subprocess.check_output(['git', '-C', str(source), 'show', 'HEAD:' + name]))
            (root / 'resources/icons').mkdir(parents=True)
            (root / 'resources/icons/test.svg').write_text('<svg fill="#ED6B21"/>')
            (root / 'resources/icons/warning.svg').write_text('<svg fill="#ED6B21"/>')
            core = root / 'src/libslic3r/GCode.cpp'
            core.parent.mkdir(parents=True, exist_ok=True)
            core.write_bytes(b'UNCHANGED_NATIVE_SLICING_ENGINE')
            changed = brand(root)
            self.assertIn('VERTEX SLICER', (root / 'version.inc').read_text())
            self.assertIn('set(SLIC3R_APP_KEY "PrusaSlicer")', (root / 'version.inc').read_text())
            self.assertNotIn('0xED6B21', (root / 'src/slic3r/GUI/Widgets/UIColors.hpp').read_text())
            self.assertIn('#70BF37', (root / 'resources/icons/test.svg').read_text())
            self.assertIn('#D94A40', (root / 'resources/icons/warning.svg').read_text())
            self.assertIn('Developed by Prusa Research', (root / 'src/slic3r/GUI/GUI_App.cpp').read_text())
            self.assertEqual(core.read_bytes(), b'UNCHANGED_NATIVE_SLICING_ENGINE')
            self.assertFalse(any('/GCode' in name for name in changed))
            self.assertIn('PRUSA_BUNDLE = "Vertex"', (root / 'src/libslic3r/PresetBundle.cpp').read_text())
            self.assertNotIn('index->add_page(page_login);', (root / 'src/slic3r/GUI/ConfigWizard.cpp').read_text())
            self.assertIn('else if (pageFFF || pageSLA)', (root / 'src/slic3r/GUI/ConfigWizard.cpp').read_text())
            self.assertIn('ShowSlicerTools(panel != m_printables_webview)', (root / 'src/slic3r/GUI/MainFrame.cpp').read_text())
            self.assertIn('/?printer=L', (root / 'src/slic3r/GUI/WebViewPanel.cpp').read_text())
            self.assertEqual((root/'src/slic3r/GUI/TopBar.cpp').read_text().count('wxRESERVE_SPACE_EVEN_IF_HIDDEN'),2)
            with self.assertRaises(ValueError):
                brand(root)


if __name__ == '__main__':
    unittest.main()
