"""Promotion d'une préversion Test éprouvée en version Stable.

Rien n'est reconstruit : les fichiers de ``test-vX.Y.Z`` (déjà testés par le CI
et utilisés en course) sont téléchargés, vérifiés contre les empreintes
officielles de GitHub et leur SHA256SUMS, renommés sans « GT7 » ni « test »,
puis publiés sous ``vX.Y.Z`` sur le même commit. Aucun tag, fichier ou version
existants ne sont supprimés ou remplacés.

Lancé uniquement par le workflow « Promouvoir en version stable » (main).
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from publish_test import (  # noqa: E402
    PUBLISH_BRANCH, REPOSITORY, SHA_PATTERN, VERSION_PATTERN, Asset, GitHub, PublicationError,
    digest, publish_release, release_assets, tag_sha, verify_remote_assets,
)

MAX_DOWNLOAD_BYTES = 200 * 1024 * 1024


def test_names(version):
    return (f"GT7-Race-Control-Ecurie-Setup-{version}-test.exe",
            f"GT7-Race-Control-Ecurie-Portable-{version}-test.zip")


def stable_names(version):
    return (f"Race-Control-Ecurie-Setup-{version}.exe", f"Race-Control-Ecurie-Portable-{version}.zip")


def stable_notes(version):
    changelog = Path(__file__).resolve().parent.parent / "CHANGELOG.md"
    section, active = [], False
    for line in changelog.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            if active:
                break
            active = line == f"## {version} Test"
        elif active:
            section.append(line)
    changes = "\n".join(section).strip()
    if not changes:
        raise PublicationError("Les évolutions de cette version sont absentes du fichier CHANGELOG.md.")
    return (f"Race Control Écurie {version} — Version stable\n\n" + changes
            + "\n\nVersion éprouvée sur le canal Test, publiée sans reconstruction. "
              "L'installateur conserve les réglages, circuits et sessions.")


def public_download(url, destination):
    """Téléchargement sans jeton depuis les publications GitHub du projet."""
    if not url.startswith(f"https://github.com/{REPOSITORY}/releases/download/"):
        raise PublicationError("Adresse de téléchargement inattendue.")
    request = Request(url, headers={"User-Agent": "Race-Control-Ecurie-Publication"})
    total = 0
    with urlopen(request, timeout=60) as response, destination.open("wb") as stream:
        while chunk := response.read(1_048_576):
            total += len(chunk)
            if total > MAX_DOWNLOAD_BYTES:
                raise PublicationError("Fichier de publication trop volumineux.")
            stream.write(chunk)


def fetch_test_build(api, version, directory, *, download=public_download):
    """Fichiers de la préversion Test, vérifiés et renommés pour le canal Stable."""
    tag = "test-v" + version
    release = api.request("GET", "/releases/tags/" + tag, missing_ok=True)
    if release is None or release.get("draft") or release.get("prerelease") is not True:
        raise PublicationError(f"La préversion Test {version} n'est pas publiée.")
    sha = tag_sha(api, tag)
    if sha is None:
        raise PublicationError("Le tag de la préversion Test est introuvable.")
    remote = release_assets(api, release)
    installer, portable = test_names(version)
    if set(remote) != {installer, portable, "SHA256SUMS.txt"}:
        raise PublicationError("La préversion Test ne contient pas exactement les fichiers attendus.")
    downloaded = {}
    for name in (installer, portable, "SHA256SUMS.txt"):
        item = remote[name]
        match = re.fullmatch(r"sha256:([0-9a-f]{64})", str(item.get("digest", "")))
        if match is None:
            raise PublicationError(f"GitHub ne fournit pas l'empreinte de {name}.")
        path = directory / ("source-" + name)
        download(item["browser_download_url"], path)
        if path.stat().st_size != item.get("size") or digest(path) != match[1]:
            raise PublicationError(f"Le fichier téléchargé diffère de la préversion publiée : {name}")
        downloaded[name] = path
    manifest = {}
    for line in downloaded["SHA256SUMS.txt"].read_text(encoding="ascii").splitlines():
        found = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_.-]+)", line)
        if not found or found[2] in manifest:
            raise PublicationError("Le fichier SHA256SUMS.txt de la préversion est incorrect.")
        manifest[found[2]] = found[1]
    if manifest != {name: digest(downloaded[name]) for name in (installer, portable)}:
        raise PublicationError("Les fichiers de la préversion ne correspondent pas à leurs empreintes de construction.")
    assets = []
    for source, target in zip((installer, portable), stable_names(version)):
        path = directory / target
        downloaded[source].replace(path)
        assets.append(Asset(path, digest(path), path.stat().st_size))
    sums = directory / "SHA256SUMS.txt"
    sums.write_bytes("".join(f"{a.sha256}  {a.name}\r\n" for a in assets).encode("ascii"))
    assets.append(Asset(sums, digest(sums), sums.stat().st_size))
    return sha, tuple(assets)


def promote(api, version, directory, *, download=public_download):
    sha, assets = fetch_test_build(api, version, directory, download=download)
    publish_release(api, "v" + version, sha, assets, prerelease=False,
                    title=f"Race Control Écurie {version}", notes=lambda: stable_notes(version))
    return sha, assets


def verify_public(version, sha, assets, token=""):
    """Le vrai client, sans jeton, doit proposer et télécharger cette version stable.

    Les contrôles de métadonnées passent par l'API authentifiée : sans jeton, l'adresse
    partagée des machines GitHub Actions épuise vite la limite de 60 requêtes par heure.
    Le client de mise à jour, lui, reste anonyme comme chez les pilotes.
    """
    os.environ.pop("GH_TOKEN", None)
    os.environ.pop("GITHUB_TOKEN", None)
    api = GitHub(token)
    release = api.request("GET", "/releases/tags/v" + version)
    if release.get("draft") or release.get("prerelease") is not False or tag_sha(api, "v" + version) != sha:
        raise PublicationError("La version stable publique ne correspond pas à la préversion promue.")
    verify_remote_assets(api, release, assets)
    from racecontrol.updates import UpdateClient, UpdateError

    with tempfile.TemporaryDirectory(prefix="race-control-stable-") as folder:
        client = UpdateClient(repository=REPOSITORY, current_version="0.0.0", data_dir=Path(folder),
                              channel="stable")
        last_error = "Aucune mise à jour proposée"
        for attempt in range(15):
            try:
                info = client.check()
                if info is not None and info.version == version:
                    break
                last_error = "La version stable n'est pas la plus récente proposée"
            except UpdateError as exc:
                last_error = str(exc)
            time.sleep(2)
        else:
            raise PublicationError(last_error)
        if info.sha256 != assets[0].sha256:
            raise PublicationError("Le client ne propose pas l'installateur promu.")
        path = client.download(info)
        if not client.verify_download(info, path):
            raise PublicationError("Le téléchargement public ne correspond pas à la version promue.")
    print(f"Version stable {version} proposée et téléchargée par le client, sans authentification.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    args = parser.parse_args()
    try:
        if not VERSION_PATTERN.fullmatch(args.version):
            raise PublicationError("Numéro de version incorrect.")
        if (os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("GITHUB_REPOSITORY") != REPOSITORY
                or os.environ.get("GITHUB_REF") != PUBLISH_BRANCH
                or os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"):
            raise PublicationError("La promotion est réservée au workflow manuel de la branche main.")
        token = os.environ.get("GH_TOKEN", "")
        if not token:
            raise PublicationError("Jeton GitHub absent : la promotion nécessite contents: write.")
        with tempfile.TemporaryDirectory(prefix="race-control-promote-") as folder:
            sha, assets = promote(GitHub(token), args.version, Path(folder))
            if not SHA_PATTERN.fullmatch(sha):
                raise PublicationError("Commit de la préversion incorrect.")
            verify_public(args.version, sha, assets, token)
        return 0
    except Exception as exc:
        print("Promotion interrompue : " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
