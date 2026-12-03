"""
Códigos QR sin librerías externas (para preparar las tablets con un enlace que se escanea).
Modo byte, corrección de errores nivel M, versiones 1 a 10 (hasta ~200 caracteres): de sobra para una dirección.
qr_svg("http://…") → texto SVG.
"""

# versión: (codewords de corrección por bloque, [(nº bloques, codewords de datos por bloque), …]) — nivel M
_BLOQUES = {
    1: (10, [(1, 16)]), 2: (16, [(1, 28)]), 3: (26, [(1, 44)]), 4: (18, [(2, 32)]), 5: (24, [(2, 43)]),
    6: (16, [(4, 27)]), 7: (18, [(4, 31)]), 8: (22, [(2, 38), (2, 39)]), 9: (22, [(3, 36), (2, 37)]),
    10: (26, [(4, 43), (1, 44)]),
}
_ALINEACION = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42],
               9: [6, 26, 46], 10: [6, 28, 50]}
_RESTO = {1: 0, 2: 7, 3: 7, 4: 7, 5: 7, 6: 7, 7: 0, 8: 0, 9: 0, 10: 0}

# --- Reed-Solomon en GF(256)
_EXP, _LOG = [0] * 512, [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _mul(a, b):
    return 0 if a == 0 or b == 0 else _EXP[_LOG[a] + _LOG[b]]


def _rs(datos, n):
    gen = [1]
    for i in range(n):
        nuevo = [0] * (len(gen) + 1)
        for j, g in enumerate(gen):
            nuevo[j] ^= g
            nuevo[j + 1] ^= _mul(g, _EXP[i])
        gen = nuevo
    resto = list(datos) + [0] * n
    for i in range(len(datos)):
        c = resto[i]
        if c:
            for j in range(1, len(gen)):
                resto[i + j] ^= _mul(gen[j], c)
    return resto[len(datos):]


def _bch(valor, gen, bits_gen):
    v = valor << (bits_gen - 1)
    alto = gen.bit_length() - 1
    while v.bit_length() - 1 >= alto:
        v ^= gen << (v.bit_length() - 1 - alto)
    return v


def _codewords(texto: bytes):
    for version in range(1, 11):
        ec, grupos = _BLOQUES[version]
        capacidad = sum(n * d for n, d in grupos)
        bits_long = 8 if version < 10 else 16
        if 4 + bits_long + 8 * len(texto) <= capacidad * 8:
            break
    else:
        raise ValueError("Texto demasiado largo para el código QR")
    bits = [0, 1, 0, 0] + [int(b) for b in format(len(texto), f"0{bits_long}b")]
    for c in texto:
        bits += [int(b) for b in format(c, "08b")]
    bits += [0] * min(4, capacidad * 8 - len(bits))
    bits += [0] * (-len(bits) % 8)
    datos = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    relleno = 0xEC
    while len(datos) < capacidad:
        datos.append(relleno)
        relleno ^= 0xEC ^ 0x11
    bloques, i = [], 0
    for n, d in grupos:
        for _ in range(n):
            bloques.append(datos[i:i + d])
            i += d
    ecs = [_rs(b, ec) for b in bloques]
    final = []
    for k in range(max(len(b) for b in bloques)):
        final += [b[k] for b in bloques if k < len(b)]
    for k in range(ec):
        final += [e[k] for e in ecs]
    return version, final


def matriz(texto: str):
    version, cw = _codewords(texto.encode("utf-8"))
    n = 17 + 4 * version
    m = [[None] * n for _ in range(n)]
    reservado = [[False] * n for _ in range(n)]

    def poner(f, c, v, res=True):
        if 0 <= f < n and 0 <= c < n:
            m[f][c] = v
            reservado[f][c] = res

    for (f0, c0) in ((0, 0), (0, n - 7), (n - 7, 0)):                 # buscadores + separadores
        for df in range(-1, 8):
            for dc in range(-1, 8):
                f, c = f0 + df, c0 + dc
                dentro = 0 <= df <= 6 and 0 <= dc <= 6
                v = dentro and (df in (0, 6) or dc in (0, 6) or (2 <= df <= 4 and 2 <= dc <= 4))
                poner(f, c, bool(v))
    for i in range(8, n - 8):                                          # temporización
        poner(6, i, i % 2 == 0)
        poner(i, 6, i % 2 == 0)
    pos = _ALINEACION[version]
    for f in pos:
        for c in pos:
            if (f, c) in ((6, 6), (6, pos[-1]), (pos[-1], 6)):
                continue
            for df in range(-2, 3):
                for dc in range(-2, 3):
                    poner(f + df, c + dc, max(abs(df), abs(dc)) != 1)
    poner(n - 8, 8, True)                                              # módulo oscuro
    for i in range(9):                                                 # zona del formato
        if not reservado[8][i]:
            poner(8, i, False)
        if not reservado[i][8]:
            poner(i, 8, False)
    for i in range(8):
        poner(8, n - 1 - i, False)
        poner(n - 1 - i, 8, False)
    if version >= 7:
        vi = (version << 12) | _bch(version, 0x1F25, 13)
        for i in range(18):
            b = bool((vi >> i) & 1)
            poner(n - 11 + i % 3, i // 3, b)
            poner(i // 3, n - 11 + i % 3, b)
    # datos en zigzag
    bits = [(c >> (7 - k)) & 1 for c in cw for k in range(8)] + [0] * _RESTO[version]
    k, col, sube = 0, n - 1, True
    while col > 0:
        if col == 6:
            col -= 1
        filas = range(n - 1, -1, -1) if sube else range(n)
        for f in filas:
            for c in (col, col - 1):
                if not reservado[f][c]:
                    m[f][c] = bool(bits[k]) if k < len(bits) else False
                    k += 1
        sube = not sube
        col -= 2

    mascaras = [lambda f, c: (f + c) % 2 == 0, lambda f, c: f % 2 == 0, lambda f, c: c % 3 == 0,
                lambda f, c: (f + c) % 3 == 0, lambda f, c: (f // 2 + c // 3) % 2 == 0,
                lambda f, c: (f * c) % 2 + (f * c) % 3 == 0, lambda f, c: ((f * c) % 2 + (f * c) % 3) % 2 == 0,
                lambda f, c: ((f + c) % 2 + (f * c) % 3) % 2 == 0]

    def con_mascara(i):
        r = [fila[:] for fila in m]
        for f in range(n):
            for c in range(n):
                if not reservado[f][c] and mascaras[i](f, c):
                    r[f][c] = not r[f][c]
        datos_fmt = (0 << 3) | i                                          # nivel M = 00
        fmt = ((datos_fmt << 10) | _bch(datos_fmt, 0x537, 11)) ^ 0x5412
        bit = lambda j: bool((fmt >> j) & 1)
        for j in range(6):
            r[j][8] = bit(j)
        r[7][8], r[8][8], r[8][7] = bit(6), bit(7), bit(8)
        for j in range(9, 15):
            r[8][14 - j] = bit(j)
        for j in range(8):
            r[8][n - 1 - j] = bit(j)
        for j in range(8, 15):
            r[n - 15 + j][8] = bit(j)
        r[n - 8][8] = True
        return r

    def penalizacion(r):
        p = 0
        for lineas in (r, [list(x) for x in zip(*r)]):
            for fila in lineas:
                cuenta = 1
                for j in range(1, n):
                    if fila[j] == fila[j - 1]:
                        cuenta += 1
                    else:
                        if cuenta >= 5:
                            p += cuenta - 2
                        cuenta = 1
                if cuenta >= 5:
                    p += cuenta - 2
                s = "".join("1" if x else "0" for x in fila)
                p += 40 * (s.count("10111010000") + s.count("00001011101"))
        for f in range(n - 1):
            for c in range(n - 1):
                if r[f][c] == r[f + 1][c] == r[f][c + 1] == r[f + 1][c + 1]:
                    p += 3
        oscuros = sum(sum(1 for x in fila if x) for fila in r)
        p += abs(oscuros * 20 - n * n * 10) // (n * n) * 10
        return p

    return min((con_mascara(i) for i in range(8)), key=penalizacion)


def qr_svg(texto: str, modulo=8, margen=4) -> str:
    r = matriz(texto)
    n = len(r)
    t = (n + 2 * margen) * modulo
    rects = "".join(f'<rect x="{(c + margen) * modulo}" y="{(f + margen) * modulo}" width="{modulo}" height="{modulo}"/>'
                    for f in range(n) for c in range(n) if r[f][c])
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {t} {t}" width="{t}" height="{t}" shape-rendering="crispEdges">'
            f'<rect width="{t}" height="{t}" fill="#fff"/><g fill="#000">{rects}</g></svg>')
