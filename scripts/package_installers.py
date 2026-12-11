#!/usr/bin/env python3
"""Build and verify the installable skill and plugin ZIPs."""
import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_STORED, BadZipFile, ZipFile, ZipInfo

from check_package import ROOT, skill_metadata


SKILL_NAME = 'plan-execute'
DISPLAY_NAME = 'Plan & Execute'
CHECKSUM_FILE = 'SHA256SUMS'
REGULAR_FILE_MODE = 0o100644
RUNTIME_FILES = (
    'SKILL.md',
    'LICENSE',
    'assets/project.template.md',
    'assets/settings.example.toml',
    'assets/task.template.md',
    'assets/tasks.template.md',
    'references/execution.md',
    'references/large-projects.md',
    'references/logs-wrapper.md',
    'references/planning.md',
    'references/settings.md',
    'scripts/validate_plan.py',
)


def read_source(name):
    path = ROOT / name
    if not path.is_file() or path.resolve() != path:
        raise ValueError(f'{name}: expected a regular source file without symlinks')
    return path.read_bytes()


def manifest_bytes(manifest):
    return (json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode('utf-8')


def installer_members(release_tag):
    runtime = {name: read_source(name) for name in RUNTIME_FILES}
    name, description, version = skill_metadata(runtime['SKILL.md'].decode('utf-8'))
    if name != SKILL_NAME or not description or not version:
        raise ValueError('SKILL.md: expected the plan-execute name, description and release version')
    if len(description) > 200:
        raise ValueError('SKILL.md: description exceeds the 200-character Claude custom-skill limit')
    if release_tag is not None and release_tag != f'v{version}':
        raise ValueError(f'release tag {release_tag!r} does not match SKILL.md version; expected v{version}')

    gemini = dict(runtime)
    gemini['LICENSE.txt'] = gemini.pop('LICENSE')
    plugin = {f'skills/{SKILL_NAME}/{path}': payload for path, payload in runtime.items()}
    common_manifest = {
        'name': name,
        'description': description,
        'version': version,
        'author': {'name': 'Georgi Ganchev'},
        'license': 'MIT',
    }
    chatgpt = {
        **common_manifest,
        '$schema': 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json',
        'extensions': {'com.openai': {'interface': {'displayName': DISPLAY_NAME}}},
    }
    antigravity = {
        **common_manifest,
        '$schema': 'https://antigravity.google/schemas/v1/plugin.json',
        'displayName': DISPLAY_NAME,
    }
    return {
        f'{SKILL_NAME}-skill.zip': {f'{SKILL_NAME}/{path}': payload for path, payload in runtime.items()},
        f'{SKILL_NAME}-gemini-skill.zip': gemini,
        f'{SKILL_NAME}-chatgpt-plugin.zip': {
            **plugin,
            'plugin.json': manifest_bytes(chatgpt),
            f'skills/{SKILL_NAME}/agents/openai.yaml': read_source('agents/openai.yaml'),
        },
        f'{SKILL_NAME}-claude-plugin.zip': {
            **plugin,
            '.claude-plugin/plugin.json': manifest_bytes(common_manifest),
        },
        f'{SKILL_NAME}-antigravity-plugin.zip': {
            **plugin,
            'plugin.json': manifest_bytes(antigravity),
        },
    }


def checksums(directory, filenames):
    lines = []
    for name in sorted(filenames):
        digest = hashlib.sha256((directory / name).read_bytes()).hexdigest()
        lines.append(f'{digest}  {name}\n')
    return ''.join(lines).encode('ascii')


def build_installers(output_dir, expected):
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.installers-', dir=output_dir) as temporary_dir:
        staging = Path(temporary_dir)
        for filename, members in expected.items():
            with ZipFile(staging / filename, 'w') as archive:
                for path, payload in sorted(members.items()):
                    # Fixed timestamp, mode and stored bytes make builds independent of host metadata and zlib.
                    member = ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
                    member.create_system = 3  # Unix file attribute encoding.
                    member.external_attr = REGULAR_FILE_MODE << 16
                    archive.writestr(member, payload)
        (staging / CHECKSUM_FILE).write_bytes(checksums(staging, expected))
        for filename in (*expected, CHECKSUM_FILE):
            (staging / filename).replace(output_dir / filename)


def verify_installers(output_dir, expected):
    for filename, members in expected.items():
        try:
            with ZipFile(output_dir / filename) as archive:
                if archive.namelist() != sorted(members):
                    raise ValueError('member list does not match the expected sorted paths (including duplicates)')
                for member in archive.infolist():
                    if (member.external_attr >> 16 != REGULAR_FILE_MODE or member.create_system != 3
                            or member.compress_type != ZIP_STORED):
                        raise ValueError(f'{member.filename}: unexpected mode or ZIP encoding')
                    payload = members[member.filename]
                    if member.file_size != len(payload) or archive.read(member) != payload:
                        raise ValueError(f'{member.filename}: bytes differ from the expected payload')
        except (BadZipFile, RuntimeError, ValueError) as error:
            raise ValueError(f'{filename}: {error}') from error

    if (output_dir / CHECKSUM_FILE).read_bytes() != checksums(output_dir, expected):
        raise ValueError(f'{CHECKSUM_FILE}: does not match the installer ZIPs')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'dist',
                        help='installer directory (default: dist under the source root)')
    parser.add_argument('--verify', action='store_true', help='check existing installers without modifying them')
    parser.add_argument('--release-tag', metavar='TAG', help='require TAG to equal v followed by the skill version')
    args = parser.parse_args()

    try:
        expected = installer_members(args.release_tag)
        if args.verify:
            verify_installers(args.output_dir, expected)
        else:
            build_installers(args.output_dir, expected)
    except (OSError, ValueError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 1
    action = 'Verified' if args.verify else 'Built'
    print(f'{action} {len(expected)} installer ZIPs and {CHECKSUM_FILE} in {args.output_dir}.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
