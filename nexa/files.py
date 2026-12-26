"""Operations are limited to one user-owned folder, with exclusive target creation."""
from pathlib import Path, PureWindowsPath
import re
import shutil
import threading

class Workspace:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()

    def path(self, name, root_ok=False):
        if name == '' and root_ok:
            return self.root
        parts = str(name).replace('\\', '/').split('/')
        if any(not p or p in {'.','..'} or p.endswith((' ','.')) or
               re.search(r'[<>:"|?*\x00-\x1f]',p) or PureWindowsPath(p).is_reserved() for p in parts):
            raise ValueError('Use a relative workspace path with a valid filename.')
        target = self.root
        for part in parts:
            target /= part
            if target.is_symlink() or getattr(target,'is_junction',lambda: False)():
                raise ValueError('Links cannot be opened as workspace files.')
        if not target.resolve().is_relative_to(self.root):
            raise ValueError('Choose a path inside the workspace.')
        return target

    def listing(self, folder=''):
        base = self.path(folder,True)
        return [dict(name=p.name,path=p.relative_to(self.root).as_posix(),folder=p.is_dir(),
                     size=0 if p.is_dir() else p.stat().st_size)
                for p in sorted(base.iterdir(), key=lambda x:(not x.is_dir(),x.name.casefold()))
                if not p.is_symlink() and not getattr(p,'is_junction',lambda:False)()]

    def write(self, name, data):
        target = self.path(name)
        with self.lock:
            with target.open('xb') as stream:
                try:
                    stream.write(data)
                except BaseException:
                    stream.close()
                    target.unlink(missing_ok=True)
                    raise
        return name

    def act(self, action, name, destination='', content=''):
        with self.lock:
            src = self.path(name)
            if action == 'folder':
                src.mkdir()
            elif action == 'file':
                self.write(name, content.encode('utf-8'))
            elif action in {'copy','move'}:
                if not src.is_file():
                    raise ValueError('Select an existing file to copy or move.')
                dst = self.path(destination)
                if dst.is_dir():
                    dst = self.path(dst.relative_to(self.root).as_posix()+'/'+src.name)
                with src.open('rb') as source, dst.open('xb') as output:
                    try:
                        shutil.copyfileobj(source,output)
                    except BaseException:
                        output.close()
                        dst.unlink(missing_ok=True)
                        raise
                if action=='move':
                    try:
                        src.unlink()
                    except OSError:
                        dst.unlink()
                        raise
                return dst.relative_to(self.root).as_posix()
            else:
                raise ValueError('Unknown workspace action.')
            return name
