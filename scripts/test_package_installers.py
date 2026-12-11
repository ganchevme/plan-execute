"""Exercise the installer archive contract through the local release command."""
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parent.parent
FILES = {
    'SKILL.md', 'LICENSE', 'scripts/validate_plan.py',
    'assets/project.template.md', 'assets/settings.example.toml',
    'assets/task.template.md', 'assets/tasks.template.md',
    'references/execution.md', 'references/large-projects.md',
    'references/logs-wrapper.md', 'references/planning.md', 'references/settings.md',
}
ARCHIVES = [
    'plan-execute-antigravity-plugin.zip', 'plan-execute-chatgpt-plugin.zip',
    'plan-execute-claude-plugin.zip', 'plan-execute-gemini-skill.zip', 'plan-execute-skill.zip',
]


class InstallerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.output = self.root / 'installers'
        skill = (ROOT / 'SKILL.md').read_text(encoding='utf-8')
        self.version = re.search(r'^  version: "([^"]+)"$', skill, re.M).group(1)

    def run_packager(self, *arguments, output=None, expected_status=0):
        result = subprocess.run(
            [sys.executable, '-B', str(ROOT / 'scripts/package_installers.py'), '--output-dir',
             str(output or self.output), *arguments],
            capture_output=True, text=True, cwd=self.root,
        )
        self.assertEqual(result.returncode, expected_status, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def assert_payload(self, archive, targets):
        self.assertEqual(archive.namelist(), sorted(targets))
        for member, source in targets.items():
            if source is not None:
                self.assertEqual(archive.read(member), (ROOT / source).read_bytes(), member)

    def test_standalone_archives_use_the_two_native_layouts(self):
        self.run_packager()
        self.assertTrue(self.output.is_dir(), 'installer build must create the requested directory')
        self.assertEqual({path.name for path in self.output.iterdir()}, {*ARCHIVES, 'SHA256SUMS'})
        with ZipFile(self.output / 'plan-execute-skill.zip') as archive:
            self.assert_payload(archive, {f'plan-execute/{name}': name for name in FILES})
        with ZipFile(self.output / 'plan-execute-gemini-skill.zip') as archive:
            targets = {name: name for name in FILES - {'LICENSE'}}
            targets['LICENSE.txt'] = 'LICENSE'
            self.assert_payload(archive, targets)

    def test_plugin_archives_use_native_manifests_and_the_shared_skill(self):
        self.run_packager()
        formats = {
            'antigravity': ('plugin.json', 'https://antigravity.google/schemas/v1/plugin.json'),
            'chatgpt': ('plugin.json', 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json'),
            'claude': ('.claude-plugin/plugin.json', None),
        }
        for target, (manifest_path, schema) in formats.items():
            with self.subTest(target=target), ZipFile(self.output / f'plan-execute-{target}-plugin.zip') as archive:
                files = {f'skills/plan-execute/{name}': name for name in FILES}
                files[manifest_path] = None
                if target == 'chatgpt':
                    files['skills/plan-execute/agents/openai.yaml'] = 'agents/openai.yaml'
                self.assert_payload(archive, files)
                manifest = json.loads(archive.read(manifest_path))
                self.assertEqual(manifest['name'], 'plan-execute')
                self.assertEqual(manifest['version'], self.version)
                self.assertEqual(manifest.get('$schema'), schema)
                self.assertLessEqual(len(manifest['description']), 200)
                self.assertEqual(manifest['author']['name'], 'Georgi Ganchev')

    def test_build_is_reproducible_and_verification_is_read_only(self):
        tag = f'v{self.version}'
        self.run_packager('--release-tag', tag)
        other = self.root / 'second'
        self.run_packager('--release-tag', tag, output=other)
        snapshot = {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in self.output.iterdir()}
        self.run_packager('--verify', '--release-tag', tag)
        self.assertEqual(snapshot, {path.name: (path.read_bytes(), path.stat().st_mtime_ns)
                                    for path in self.output.iterdir()})
        for name, (payload, _) in snapshot.items():
            self.assertEqual(payload, (other / name).read_bytes(), name)
        self.assertEqual((self.output / 'SHA256SUMS').read_text(encoding='ascii'), self.checksums())

    def checksums(self):
        return ''.join(f'{hashlib.sha256((self.output / name).read_bytes()).hexdigest()}  {name}\n'
                       for name in ARCHIVES)

    def test_verification_rejects_changed_payload_even_with_matching_checksum(self):
        self.run_packager()
        path = self.output / 'plan-execute-skill.zip'
        with ZipFile(path) as archive:
            members = [(info, archive.read(info)) for info in archive.infolist()]
        with ZipFile(path, 'w') as archive:
            for info, payload in members:
                archive.writestr(info, b'changed skill' if info.filename.endswith('/SKILL.md') else payload)
        (self.output / 'SHA256SUMS').write_text(self.checksums(), encoding='ascii')
        message = self.run_packager('--verify', expected_status=1)
        self.assertIn('plan-execute/SKILL.md', message)

    def test_verification_rejects_changed_checksum(self):
        self.run_packager()
        (self.output / 'SHA256SUMS').write_text('0' * 64 + '\n', encoding='ascii')
        message = self.run_packager('--verify', expected_status=1)
        self.assertIn('SHA256SUMS', message)

    def test_rejects_mismatched_tag_without_creating_output(self):
        message = self.run_packager('--release-tag', 'v0.0.0', expected_status=1)
        self.assertIn('v0.0.0', message)
        self.assertIn(f'v{self.version}', message)
        self.assertFalse(self.output.exists())


if __name__ == '__main__':
    unittest.main()
