"""Publish only the generated page and its referenced pictures."""
from pathlib import Path
import re
from shutil import copyfile
import subprocess
from tempfile import TemporaryDirectory


def publish(out):
    def git(folder, *args):
        return subprocess.check_output(['git', *args], cwd=folder, text=True).strip()

    root = Path(__file__).resolve().parent
    remote = git(root, 'remote', 'get-url', '--push', 'origin')
    branch = 'refs/heads/gh-pages'
    html = (out/'index.html').read_text(encoding='utf8')
    images = set(re.findall(r'<img [^>]*src="([^"]+)"', html))
    if not images or not all(re.fullmatch(r'(?:haehn|mpsych|[0-9]{18,20})\.jpg', name) for name in images):
        raise ValueError('Refusing to publish an empty feed or unexpected image path')
    with TemporaryDirectory() as folder:
        stage = Path(folder)
        git(stage, 'init', '-q')
        parent = []
        if git(root, 'ls-remote', '--heads', remote, branch):
            git(stage, 'fetch', '--depth=1', remote, branch)
            if '.linkedin-feed' not in git(stage, 'ls-tree', '--name-only', 'FETCH_HEAD').splitlines():
                raise ValueError('Existing gh-pages branch belongs to another site')
            parent = ['-p', git(stage, 'rev-parse', 'FETCH_HEAD')]
        for name in images | {'index.html'}:
            copyfile(out/name, stage/name)
        for name in ('.nojekyll', '.linkedin-feed'):
            (stage/name).touch()
        git(stage, 'add', '-f', '.')
        tree = git(stage, 'write-tree')
        if parent and tree == git(stage, 'rev-parse', 'FETCH_HEAD^{tree}'):
            print('Pages is already up to date.')
            return
        commit = git(stage, '-c', 'user.name=Feed publisher', '-c',
                     'user.email=feed@users.noreply.github.com', 'commit-tree', tree,
                     *parent, '-m', 'Update LinkedIn feed')
        git(stage, 'push', remote, commit + ':' + branch)
        print('Pushed feed to gh-pages.')
