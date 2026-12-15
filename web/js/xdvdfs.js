// Port of game_loader.XdvdfsReader. Reads an Original Xbox .iso/.xiso lazily through Blob.slice(),
// so a multi-GB image is never loaded into memory.

const SECTOR_SIZE = 2048;
const MAGIC = "MICROSOFT*XBOX*MEDIA";
const CANDIDATE_OFFSETS = [0x0, 0x18300000, 0x0fd90000, 0x02080000];

async function readBytes(file, offset, size) {
  return new Uint8Array(await file.slice(offset, offset + size).arrayBuffer());
}

function ascii(bytes, start, len) {
  return String.fromCharCode(...bytes.subarray(start, start + len));
}

function safeParts(parts) {
  for (const p of parts) {
    if (!p || p === "." || p === ".." || /[/\\:]/.test(p)) {
      throw new Error(`Unsafe ISO entry component: ${JSON.stringify(p)}`);
    }
  }
  return parts;
}

export class XdvdfsReader {
  constructor(file) {
    this.file = file;
    this.baseOffset = 0;
    this.rootSector = 0;
    this.rootSize = 0;
    this._entries = null;
  }

  static async open(file) {
    const reader = new XdvdfsReader(file);
    await reader._detectVolume();
    return reader;
  }

  async _detectVolume() {
    for (const base of CANDIDATE_OFFSETS) {
      const volOff = base + 32 * SECTOR_SIZE;
      if (volOff + SECTOR_SIZE > this.file.size) continue;
      const sec = await readBytes(this.file, volOff, SECTOR_SIZE);
      if (ascii(sec, 0, 20) === MAGIC && ascii(sec, 0x7ec, 20) === MAGIC) {
        const dv = new DataView(sec.buffer);
        this.baseOffset = base;
        this.rootSector = dv.getUint32(20, true);
        this.rootSize = dv.getUint32(24, true);
        return;
      }
    }
    throw new Error(
      `'${this.file.name}' no contiene una partición XDVDFS válida de Xbox original (no se encontró MICROSOFT*XBOX*MEDIA).`
    );
  }

  _spanOffset(sector, size) {
    const off = this.baseOffset + sector * SECTOR_SIZE;
    if (off < 0 || off + size > this.file.size) {
      throw new Error(`Sector span out of bounds: sector=${sector}, size=${size}`);
    }
    return off;
  }

  async _walkDir(sector, size, prefix, out, seen) {
    if (sector === 0 || size === 0) return;
    const key = `${sector}:${size}`;
    if (seen.has(key)) return;
    seen.add(key);
    const buf = await readBytes(this.file, this._spanOffset(sector, size), size);
    const dv = new DataView(buf.buffer);

    const stack = [0];
    const visited = new Set();
    const subdirs = [];
    while (stack.length) {
      const pos = stack.pop();
      if (visited.has(pos) || pos + 14 > buf.length) continue;
      visited.add(pos);

      const left = dv.getUint16(pos, true);
      const right = dv.getUint16(pos + 2, true);
      const startSec = dv.getUint32(pos + 4, true);
      const fileSize = dv.getUint32(pos + 8, true);
      const attrs = buf[pos + 12];
      const nameLen = buf[pos + 13];
      if (left === 0xffff && right === 0xffff) continue;
      if (pos + 14 + nameLen > buf.length) continue;

      // True ISO-8859-1 like Python's "latin1" (TextDecoder("latin1") is really windows-1252).
      const name = ascii(buf, pos + 14, nameLen);
      if (left && left !== 0xffff && left * 4 < buf.length) stack.push(left * 4);
      if (right && right !== 0xffff && right * 4 < buf.length) stack.push(right * 4);
      if (!name) continue;

      const parts = safeParts([...prefix, name]);
      if (attrs & 0x10) {
        if (startSec && fileSize) subdirs.push([startSec, fileSize, parts]);
      } else {
        out.push({ path: parts.join("/"), startSector: startSec, size: fileSize, attrs });
      }
    }
    for (const [s, sz, parts] of subdirs) await this._walkDir(s, sz, parts, out, seen);
  }

  async listFiles() {
    if (!this._entries) {
      const entries = [];
      await this._walkDir(this.rootSector, this.rootSize, [], entries, new Set());
      entries.sort((a, b) => (a.path.toLowerCase() < b.path.toLowerCase() ? -1 : 1));
      this._entries = entries;
    }
    return this._entries;
  }

  /** Blob view of one file inside the image (no data is read until it is streamed). */
  blobFor(entry) {
    const off = this._spanOffset(entry.startSector, entry.size);
    return this.file.slice(off, off + entry.size);
  }

  get kindLabel() {
    return this.baseOffset !== 0 ? "Redump/XGD1 ISO" : "XISO";
  }
}
