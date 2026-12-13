import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT=Path(__file__).resolve().parent
class OriginalLArtwork(unittest.TestCase):
    def test_original_sheet_and_wordmark(self):
        source=ROOT.parent/'vertex_slicer/reference/Vertex/vertex_l.svg'
        self.assertEqual(source.read_bytes(),(ROOT/'assets/vertex-l-sheet.svg').read_bytes())
        paths={p.get('id'):p for p in ET.parse(source).iter() if p.tag.endswith('path')}
        for name in ('vertex-l-wordmark.svg','vertex-l-logo.svg'):
            artwork=ET.parse(ROOT/'assets'/name)
            for p in artwork.iter():
                if p.tag.endswith('path'):
                    self.assertEqual(p.get('d'),paths[p.get('id')].get('d'))
                    self.assertIn('#000000',p.get('style'))
                    self.assertNotIn('#ffffff',p.get('style'))
            self.assertFalse(any(p.tag.endswith('text') for p in artwork.iter()))

if __name__=='__main__':unittest.main()
