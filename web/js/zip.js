// Streaming ZIP writer (stored, no compression) with ZIP64 support for packages over 4 GB.
// Entries are written one after another to a WritableStream, so a multi-GB game never sits in memory.
// Each Original Xbox file is under 4 GB (XDVDFS stores sizes as u32): only offsets and totals need ZIP64.

// --- CRC-32 (slicing-by-8, fast enough for multi-GB inputs) ---

const CRC_TABLES = (() => {
  const t = Array.from({ length: 8 }, () => new Uint32Array(256));
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    t[0][n] = c >>> 0;
  }
  for (let n = 0; n < 256; n++) {
    let c = t[0][n];
    for (let k = 1; k < 8; k++) {
      c = t[0][c & 0xff] ^ (c >>> 8);
      t[k][n] = c >>> 0;
    }
  }
  return t;
})();

/** Update a running CRC-32. Start with crc = 0, keep passing the result back in. */
export function crc32Update(crc, bytes) {
  const [t0, t1, t2, t3, t4, t5, t6, t7] = CRC_TABLES;
  let c = ~crc >>> 0;
  let i = 0;
  const n = bytes.length;
  for (; i + 8 <= n; i += 8) {
    c ^= bytes[i] | (bytes[i + 1] << 8) | (bytes[i + 2] << 16) | (bytes[i + 3] << 24);
    c =
      t7[c & 0xff] ^
      t6[(c >>> 8) & 0xff] ^
      t5[(c >>> 16) & 0xff] ^
      t4[c >>> 24] ^
      t3[bytes[i + 4]] ^
      t2[bytes[i + 5]] ^
      t1[bytes[i + 6]] ^
      t0[bytes[i + 7]];
  }
  for (; i < n; i++) c = t0[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
  return ~c >>> 0;
}

// --- ZIP structures ---

const U32_MAX = 0xffffffff;
const FLAG_UTF8 = 0x0800;
const FLAG_DESCRIPTOR = 0x0008;

function dosDateTime(d = new Date()) {
  const time = (d.getHours() << 11) | (d.getMinutes() << 5) | (d.getSeconds() >> 1);
  const date = ((Math.max(d.getFullYear(), 1980) - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate();
  return { time, date };
}

export class ZipWriter {
  /** @param {WritableStreamDefaultWriter} writer */
  constructor(writer) {
    this.w = writer;
    this.offset = 0;
    this.entries = [];
    this.stamp = dosDateTime();
    this.enc = new TextEncoder();
  }

  async _write(bytes) {
    const n = bytes.length; // read before writing: a sink may take ownership of the buffer
    if (!n) return;
    await this.w.ready;
    await this.w.write(bytes);
    this.offset += n;
  }

  _localHeader(nameBytes, flags) {
    const h = new DataView(new ArrayBuffer(30));
    h.setUint32(0, 0x04034b50, true);
    h.setUint16(4, 20, true); // version needed
    h.setUint16(6, flags, true);
    h.setUint16(8, 0, true); // stored
    h.setUint16(10, this.stamp.time, true);
    h.setUint16(12, this.stamp.date, true);
    // crc and sizes stay 0: they follow in the data descriptor
    h.setUint16(26, nameBytes.length, true);
    return new Uint8Array(h.buffer);
  }

  async addDirectory(path) {
    const name = path.replace(/\/?$/, "/");
    const nameBytes = this.enc.encode(name);
    this.entries.push({ nameBytes, flags: FLAG_UTF8, crc: 0, size: 0, offset: this.offset, dir: true });
    await this._write(this._localHeader(nameBytes, FLAG_UTF8));
    await this._write(nameBytes);
  }

  /** Add a file from a Blob (streamed) or a Uint8Array. */
  async addFile(path, data, { onBytes, signal } = {}) {
    const nameBytes = this.enc.encode(path);
    const flags = FLAG_UTF8 | FLAG_DESCRIPTOR;
    const entry = { nameBytes, flags, crc: 0, size: 0, offset: this.offset, dir: false };
    await this._write(this._localHeader(nameBytes, flags));
    await this._write(nameBytes);

    const consume = async (chunk) => {
      const n = chunk.length;
      entry.crc = crc32Update(entry.crc, chunk);
      entry.size += n;
      await this._write(chunk);
      onBytes?.(n);
    };
    if (data instanceof Blob) {
      const reader = data.stream().getReader();
      try {
        for (;;) {
          signal?.throwIfAborted();
          const { done, value } = await reader.read();
          if (done) break;
          await consume(value);
        }
      } finally {
        reader.releaseLock();
      }
    } else {
      await consume(data);
    }
    if (entry.size > U32_MAX) throw new Error(`${path}: file over 4 GB`);

    const dd = new DataView(new ArrayBuffer(16));
    dd.setUint32(0, 0x08074b50, true);
    dd.setUint32(4, entry.crc, true);
    dd.setUint32(8, entry.size, true);
    dd.setUint32(12, entry.size, true);
    await this._write(new Uint8Array(dd.buffer));
    this.entries.push(entry);
  }

  /** Write the central directory (with ZIP64 records when needed) and close the stream. */
  async close() {
    const cdStart = this.offset;
    for (const e of this.entries) {
      const zip64 = e.offset >= U32_MAX;
      const extraLen = zip64 ? 12 : 0;
      const c = new DataView(new ArrayBuffer(46 + extraLen));
      c.setUint32(0, 0x02014b50, true);
      c.setUint16(4, 45, true); // made by: MS-DOS attributes, spec 4.5
      c.setUint16(6, zip64 ? 45 : 20, true);
      c.setUint16(8, e.flags, true);
      c.setUint16(10, 0, true);
      c.setUint16(12, this.stamp.time, true);
      c.setUint16(14, this.stamp.date, true);
      c.setUint32(16, e.crc, true);
      c.setUint32(20, e.size, true);
      c.setUint32(24, e.size, true);
      c.setUint16(28, e.nameBytes.length, true);
      c.setUint16(30, extraLen, true);
      c.setUint32(38, e.dir ? 0x10 : 0x20, true);
      c.setUint32(42, zip64 ? U32_MAX : e.offset, true);
      if (zip64) {
        c.setUint16(46, 0x0001, true);
        c.setUint16(48, 8, true);
        c.setBigUint64(50, BigInt(e.offset), true);
      }
      const bytes = new Uint8Array(c.buffer);
      await this._write(bytes.subarray(0, 46));
      await this._write(e.nameBytes);
      await this._write(bytes.subarray(46));
    }
    const cdSize = this.offset - cdStart;
    const count = this.entries.length;
    const needZip64 = count >= 0xffff || cdStart >= U32_MAX || cdSize >= U32_MAX;

    if (needZip64) {
      const z = new DataView(new ArrayBuffer(56 + 20));
      const eocd64 = this.offset;
      z.setUint32(0, 0x06064b50, true);
      z.setBigUint64(4, 44n, true);
      z.setUint16(12, 45, true);
      z.setUint16(14, 45, true);
      z.setBigUint64(24, BigInt(count), true);
      z.setBigUint64(32, BigInt(count), true);
      z.setBigUint64(40, BigInt(cdSize), true);
      z.setBigUint64(48, BigInt(cdStart), true);
      z.setUint32(56, 0x07064b50, true);
      z.setBigUint64(64, BigInt(eocd64), true);
      z.setUint32(72, 1, true);
      await this._write(new Uint8Array(z.buffer));
    }

    const end = new DataView(new ArrayBuffer(22));
    end.setUint32(0, 0x06054b50, true);
    end.setUint16(8, Math.min(count, 0xffff), true);
    end.setUint16(10, Math.min(count, 0xffff), true);
    end.setUint32(12, Math.min(cdSize, U32_MAX), true);
    end.setUint32(16, Math.min(cdStart, U32_MAX), true);
    await this._write(new Uint8Array(end.buffer));
    await this.w.close();
  }
}
