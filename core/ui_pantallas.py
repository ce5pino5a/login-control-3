"""Pantallas en vivo de la derecha: mostrar, ocultar, zoom, agrandar y gestos.

3-12-2026 (auditoría 10): parte de app.py; la clase App la hereda. Mismo código que antes."""
from .ui_comun import *  # noqa: F401,F403 (los mismos nombres que tenía app.py)


class ScreenGrid:
    """Todas las pantallas en un solo lienzo dentro de la ventana principal."""

    def __init__(self, parent, app):
        self.app = app
        self.canvas = tk.Canvas(parent, background=theme.PALETTE["canvas"], highlightthickness=0)
        self.serials = []
        self.page = 0
        self.show_all = tk.BooleanVar(master=parent, value=False)
        self.focus = None  # teléfono mostrado solo y en calidad alta
        self.enlarged = None  # teléfono agrandado con doble clic; los demás siguen en la franja
        self.pending_tap = None  # (serie, id de after, gesto) esperando por si es un doble clic
        self.skip_release = False  # el segundo clic de un doble clic no es un toque
        self.last_featured = []  # teléfonos en el escenario grande del zoom adaptativo
        self.tiles = {}
        self.size_requests = {}  # serie -> cuándo se pidió en segundo plano su tamaño real (prefetch_size)
        self.size = (800, 600)
        self.press = None
        self.canvas.bind("<Configure>", self.on_resize)
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Button-3>", self.on_right_click)
        self.canvas.bind("<MouseWheel>", self.on_wheel)
        self.canvas.bind("<KeyPress>", app.on_pc_key)
        self.canvas.bind("<FocusIn>", app.show_active)
        self.canvas.bind("<FocusOut>", app.show_active)
        self.canvas.after(100, self.tick)

    # Distribución

    def build_pager(self, parent):
        self.pager = ttk.Frame(parent, style="Header.TFrame", padding=(10, 5))
        self.previous_button = ttk.Button(self.pager, text="‹", width=3, command=lambda: self.change_page(-1))
        self.previous_button.pack(side="left")
        self.page_label = ttk.Label(self.pager, style="Badge.TLabel")
        self.page_label.pack(side="left", padx=8)
        self.next_button = ttk.Button(self.pager, text="›", width=3, command=lambda: self.change_page(1))
        self.next_button.pack(side="left")
        ttk.Checkbutton(self.pager, text="Ver todas", variable=self.show_all,
                        command=self.layout).pack(side="right", padx=5)

    def page_count(self):
        return max(1, math.ceil(len(self.serials) / SCREENS_PER_PAGE))

    def update_pager(self):
        if len(self.serials) <= SCREENS_PER_PAGE or self.focus in self.serials:
            self.pager.pack_forget()
            return
        if not self.pager.winfo_manager():
            self.pager.pack(fill="x", before=self.canvas)
        show_all = self.show_all.get()
        start = self.page * SCREENS_PER_PAGE
        end = min(start + SCREENS_PER_PAGE, len(self.serials))
        self.page_label.config(text=(f"{len(self.serials)} pantallas" if show_all else
                                     f"{start + 1}–{end} de {len(self.serials)}"))
        self.previous_button.state(["disabled"] if show_all or self.page == 0 else ["!disabled"])
        self.next_button.state(["disabled"] if show_all or self.page + 1 >= self.page_count() else ["!disabled"])

    def change_page(self, step):
        self.page = min(max(self.page + step, 0), self.page_count() - 1)
        self.layout()

    def visible(self):
        if self.focus in self.serials:
            return [self.focus]
        if self.show_all.get():
            return self.serials
        start = self.page * SCREENS_PER_PAGE
        return self.serials[start:start + SCREENS_PER_PAGE]

    def featured(self):
        """Teléfono agrandado con doble clic o, si no hay, zoom adaptativo a los seleccionados visibles."""
        if self.focus in self.serials:
            return []
        shown = self.visible()
        if self.enlarged in shown and len(shown) > 1:
            return [self.enlarged]
        if not self.app.zoom_var.get():
            return []
        selected = set(self.app.tree.selection())
        chosen = [s for s in shown if s in selected]
        return chosen if 0 < len(chosen) < len(shown) else []

    def set_serials(self, serials):
        if serials != self.serials:
            current = self.visible()
            anchor = current[0] if current else None
            self.serials = serials
            if self.focus not in serials:
                self.focus = None
            if self.enlarged not in serials:
                self.enlarged = None
            if not self.show_all.get() and anchor in serials:
                self.page = serials.index(anchor) // SCREENS_PER_PAGE
            self.page = min(self.page, self.page_count() - 1)
            self.layout()

    def on_selection(self):
        """La selección cambió: rehacer la distribución solo si cambian los teléfonos destacados."""
        if self.featured() != self.last_featured:
            self.layout()

    def on_resize(self, event):
        self.size = (event.width, event.height)
        self.layout()

    @staticmethod
    def arrange(count, width, height):
        """Columnas y tamaño de celda que dan el teléfono vertical más grande posible en ese rectángulo."""
        best = None
        for cols in range(1, count + 1):
            rows = math.ceil(count / cols)
            cw = (width - GAP) / cols - GAP
            ch = (height - GAP) / rows - GAP - CAPTION
            phone_h = min(ch, cw / PHONE_RATIO)
            if best is None or phone_h > best[0]:
                best = (phone_h, cols, cw, ch)
        return best

    def regions(self, shown, featured):
        """[(teléfonos, x, y, ancho, alto)]: todo el lienzo, o escenario grande + franja con el resto."""
        width, height = self.size
        if not featured:
            return [(shown, 0, 0, width, height)]
        rest = [s for s in shown if s not in featured]
        # La franja crece con el número de teléfonos que quedan en ella, sin pasar de un tercio.
        strip = width * min(ZOOM_STRIP_MAX, ZOOM_STRIP_BASE + ZOOM_STRIP_STEP * len(rest))
        # Pero no más ancha de lo que los teléfonos de la franja aprovechan a lo alto de la ventana.
        phone_h, cols, cw, _ = self.arrange(len(rest), strip, height)
        strip = max(ZOOM_STRIP_MIN, min(strip, cols * (phone_h * PHONE_RATIO + GAP) + GAP))
        stage = width - strip
        return [(featured, 0, 0, stage, height), (rest, stage, 0, strip, height)]

    def layout(self):
        """Reparte el lienzo en celdas con el teléfono vertical más grande posible."""
        self.update_pager()
        self.press = None
        self.canvas.delete("all")
        self.tiles = {}
        for stream in self.app.ctrl.streams.snapshot().values():
            stream.objetivo = None  # draw_all se lo vuelve a poner a las que se vean
        shown = self.visible()
        featured = self.featured()
        self.last_featured = featured
        self.app.sync_zoom_quality(featured)
        width, height = self.size
        if not shown:
            cx, cy = width / 2, height / 2 - 36
            p = theme.PALETTE
            self.canvas.create_rectangle(cx - 24, cy - 72, cx + 24, cy + 8,
                                         outline=p["border"], width=2)
            self.canvas.create_line(cx - 10, cy - 62, cx + 10, cy - 62, fill=p["accent"], width=3)
            self.canvas.create_oval(cx - 3, cy - 4, cx + 3, cy + 2, fill=p["accent"], outline="")
            self.canvas.create_text(cx, cy + 48, fill=p["text"], font=theme.head_font(17),
                                    width=max(width - 48, 120), text="Todo listo para conectar", justify="center")
            self.canvas.create_text(cx, cy + 100, fill=p["muted"], font=theme.FONT,
                                    width=max(width - 60, 120), justify="center",
                                    text=("Activa las pantallas desde Teléfonos para ver tus dispositivos." if self.app.ctrl.ready() else
                                          "Conecta un Android por USB y autoriza la depuración.\nSu pantalla aparecerá aquí en tiempo real."))
            return
        regions = self.regions(shown, featured)
        if len(regions) > 1:
            x = regions[1][1]
            self.canvas.create_line(x, GAP, x, height - GAP, fill=theme.PALETTE["border"])
        for serials, rx, ry, rw, rh in regions:
            self.place(serials, rx, ry, rw, rh)

    def place(self, shown, rx, ry, width, height):
        _, cols, cw, ch = self.arrange(len(shown), width, height)
        for i, serial in enumerate(shown):
            row_count = min(cols, len(shown) - (i // cols) * cols)
            offset = (cols - row_count) * (cw + GAP) / 2
            x = rx + GAP + offset + (i % cols) * (cw + GAP)
            y = ry + GAP + (i // cols) * (ch + CAPTION + GAP)
            name = self.app.ctrl.display_name(serial)
            name = name if len(name) <= 24 else name[:23] + "…"
            label = f"{name} · {serial[-5:]}" if name != serial else serial
            if cw < CAPTION_FULL_MIN:  # celda angosta (franja del zoom): solo el final de la serie
                label = serial[-5:]
            tile = {
                "cell": (x, y, cw, ch),
                "border": self.canvas.create_rectangle(x - 2, y - 2, x + cw + 2, y + ch + 2,
                                                       outline=COLORS["normal"], width=2),
                "image": self.canvas.create_image(x, y, anchor="nw"),
                "status": self.canvas.create_text(x + cw / 2, y + ch / 2, fill=theme.PALETTE["muted"], width=max(cw - 8, 20),
                                                  font=theme.FONT_SMALL, text="Conectando…"),
                "caption": self.canvas.create_text(x + cw / 2, y + ch + CAPTION / 2 + 1, fill=theme.PALETTE["text"],
                                                   font=theme.bold_font(9),
                                                   text=label + ("  ⤡" if serial == self.focus else
                                                                 "  ⤢" if serial == self.enlarged else "")),
                "photo": None, "shown": -1, "rect": None, "frame": None, "state": None, "stream": None,
            }
            self.tiles[serial] = tile

    # Dibujo: copia el último cuadro de cada teléfono, solo si cambió

    def tick(self):
        if self.app.closing:
            return
        try:
            self.draw_all()
        except Exception as e:
            self.app.report_error("dibujar las pantallas", e)
        finally:
            # Siempre se vuelve a programar: un fallo en un cuadro no debe congelar las pantallas.
            self.canvas.after(80, self.tick)

    def draw_all(self):
        streams = self.app.ctrl.streams.snapshot()
        selected = set(self.app.tree.selection())
        for serial, tile in list(self.tiles.items()):
            stream = streams.get(serial)
            if stream is not tile["stream"]:
                tile["stream"] = stream
                tile["shown"] = -1
                tile["photo"] = None
                tile["rect"] = None
                self.canvas.itemconfig(tile["image"], image="")
            if stream is not None:
                celda = tile["cell"][2:]
                if stream.objetivo != celda:
                    stream.objetivo = celda  # 3-12-2026: el hilo de la pantalla reduce los cuadros a este tamaño
            frame_id = stream.frame_id if stream else 0
            frame = stream.frame if stream else None
            if frame is not None and frame_id != tile["shown"]:
                reducido = stream.reducido
                self.draw_frame(tile, frame, reducido[1] if reducido and reducido[0] == frame_id else None)
                tile["shown"] = frame_id
            if stream is not None and self.app.ctrl.adb.cached_screen_size(serial) is None:
                self.prefetch_size(serial)
            status = stream.status if stream else "pantalla oculta"
            if tile["state"] != status:
                tile["state"] = status
                self.canvas.itemconfig(tile["status"], text=status)
                self.canvas.tag_raise(tile["status"])
            color = COLORS["active"] if serial == self.app.active else (
                COLORS["selected"] if serial in selected else COLORS["normal"])
            self.canvas.itemconfig(tile["border"], outline=color)

    def prefetch_size(self, serial):
        """3-12-2026: el tamaño real de la pantalla se lee con adb en segundo plano (como mucho cada 10 s por
        teléfono), así un toque nunca espera a adb en el hilo de la interfaz."""
        now = time.monotonic()
        if now - self.size_requests.get(serial, float("-inf")) < 10:
            return
        self.size_requests[serial] = now

        def read():
            try:
                self.app.ctrl.adb.screen_size(serial)
            except Exception:
                pass  # se reintenta en 10 s; mientras, los toques usan el último tamaño conocido

        self.app.pool.submit(read)

    def draw_frame(self, tile, frame, reducido=None):
        x, y, cw, ch = tile["cell"]
        w, h = encajar(frame.width, frame.height, (cw, ch))
        # Normalmente el hilo de la pantalla ya lo dejó de este tamaño; si no (la distribución acaba de
        # cambiar), se reduce aquí como antes.
        img = reducido if reducido is not None and reducido.size == (w, h) else frame.resize((w, h), Image.BILINEAR)
        photo = tile["photo"]
        if photo and photo.width() == w and photo.height() == h:
            photo.paste(img)
        else:
            tile["photo"] = ImageTk.PhotoImage(img)
            self.canvas.itemconfig(tile["image"], image=tile["photo"])
        ix, iy = x + (cw - w) / 2, y + (ch - h) / 2
        self.canvas.coords(tile["image"], ix, iy)
        # El borde abraza la imagen, no la celda entera (en el zoom la celda puede ser mucho más ancha).
        self.canvas.coords(tile["border"], ix - 2, iy - 2, ix + w + 2, iy + h + 2)
        self.canvas.coords(tile["caption"], ix + w / 2, iy + h + CAPTION / 2 + 1)
        tile["caption_y"] = iy + h
        tile["rect"] = (ix, iy, w, h)
        tile["frame"] = frame.size

    # Ratón

    def hit(self, x, y):
        """(serie, parte) bajo el puntero: 'pantalla' o 'nombre'."""
        for serial, tile in self.tiles.items():
            cx, cy, cw, ch = tile["cell"]
            name_y = tile.get("caption_y", cy + ch)
            if cx <= x <= cx + cw and name_y < y <= name_y + CAPTION:
                return serial, "nombre"
            r = tile["rect"]
            if r and r[0] <= x <= r[0] + r[2] and r[1] <= y <= r[1] + r[3]:
                return serial, "pantalla"
        return None, None

    def to_device(self, serial, x, y):
        """Del lienzo a píxeles del teléfono, con la orientación que muestra el video."""
        tile = self.tiles[serial]
        ix, iy, w, h = tile["rect"]
        u = min(max((x - ix) / w, 0), 1)
        v = min(max((y - iy) / h, 0), 1)
        # 3-12-2026: tamaño guardado o el último usado con este teléfono; adb solo si no hay ninguno (caso raro).
        size = self.app.ctrl.adb.cached_screen_size(serial) or self.app.ctrl.last_size.get(serial)
        real_w, real_h = size or self.app.ctrl.adb.screen_size(serial)
        fw, fh = tile["frame"]
        if (fw > fh) != (real_w > real_h):
            real_w, real_h = real_h, real_w
        self.app.ctrl.last_size[serial] = (real_w, real_h)
        return u * (real_w - 1), v * (real_h - 1)

    def on_press(self, event):
        self.canvas.focus_set()  # desde aquí el teclado del PC escribe en el teléfono activo
        serial, part = self.hit(event.x, event.y)
        if part == "nombre":
            self.app.toggle_focus(serial)
        elif part == "pantalla":
            if event.state & 0x0004:  # Ctrl+clic = seleccionar
                self.app.toggle_selection(serial)
                return
            if self.pending_tap and self.pending_tap[0] == serial:
                # Segundo clic a tiempo: es un doble clic. El toque pendiente no se manda.
                self.canvas.after_cancel(self.pending_tap[1])
                self.pending_tap = None
                self.skip_release = True
                self.app.toggle_enlarge(serial)
                return
            self.flush_tap()
            self.press = (serial, event.x, event.y, time.time())

    def on_release(self, event):
        if self.skip_release:
            self.skip_release = False
            self.press = None
            return
        if not self.press:
            return
        serial, x0, y0, t0 = self.press
        self.press = None
        if serial not in self.tiles or not self.tiles[serial]["rect"]:
            return
        moved = abs(event.x - x0) >= 8 or abs(event.y - y0) >= 8
        held = time.time() - t0
        args = (serial, self.to_device(serial, x0, y0), self.to_device(serial, event.x, event.y), held, moved)
        if not moved and held < 0.5:
            # Toque simple: esperar un momento por si es el primer clic de un doble clic.
            after_id = self.canvas.after(DOUBLE_CLICK_MS, self.flush_tap)
            self.pending_tap = (serial, after_id, args)
        else:
            self.app.gesture(*args)

    def flush_tap(self):
        """Manda ya el toque que esperaba (pasó el tiempo del doble clic o empezó otro gesto)."""
        if self.pending_tap:
            _, after_id, args = self.pending_tap
            self.pending_tap = None
            self.canvas.after_cancel(after_id)
            self.app.gesture(*args)

    def on_right_click(self, event):
        serial, _ = self.hit(event.x, event.y)
        if serial:
            self.app.toggle_selection(serial)

    def on_wheel(self, event):
        serial, part = self.hit(event.x, event.y)
        if part != "pantalla":
            return
        self.flush_tap()
        tile = self.tiles[serial]
        ix, iy, w, h = tile["rect"]
        top, bottom = iy + h * 0.35, iy + h * 0.65
        y1, y2 = (top, bottom) if event.delta > 0 else (bottom, top)
        cx = ix + w / 2
        self.app.gesture(serial, self.to_device(serial, cx, y1), self.to_device(serial, cx, y2), 0.25, True)


class PantallasMixin:
    """Parte de la ventana (App), movida tal cual desde app.py."""

    # Configuración

    def show_quality(self):
        streams = self.ctrl.streams
        level = "alta" if streams.grid_level() == "hd" else "normal"
        count = len(streams.streams)
        self.quality_label.config(text=f"{count} pantalla{'s' if count != 1 else ''}  ·  Calidad {level}")
        self.refresh_overview()

    # Pantallas

    def start_screens(self, serials):
        """También lo llama Claude desde otro hilo: no toca widgets de Tk."""
        if not self.ctrl.streams.available:
            raise RuntimeError(self.ctrl.streams.problem)
        if not serials:
            raise RuntimeError("no hay teléfonos conectados")
        serials = list(serials)
        for serial in serials:
            self.ctrl.streams.start(serial)
        # 3-12-2026: `hidden` solo lo cambia el hilo de la interfaz (este método corre en el del puente).
        self.events.put(("done", lambda _r: self.hidden.difference_update(serials), None, None, None))
        return f"{len(serials)} pantalla(s) en la ventana de Login Control 3.0"

    def hide_screens(self):
        for serial in self.targets():
            self.hidden.add(serial)
            self.ctrl.streams.stop(serial)
        self.grid.set_serials([s for s in self.grid.serials if self.ctrl.streams.running(s)])
        self.ctrl.streams.rebalance()
        self.show_quality()

    def toggle_zoom(self):
        try:
            config.save({"auto_zoom": self.zoom_var.get()})
        except (OSError, ValueError) as e:
            self.log(f"No se pudo guardar el zoom adaptativo en config.json: {e}")
        self.grid.layout()

    def sync_zoom_quality(self, featured):
        """Pocos destacados: calidad alta, como el doble clic. Los que dejan de estarlo vuelven a la normal."""
        streams = self.ctrl.streams
        want = set(featured) if len(featured) <= ZOOM_HD else set()
        changes = [(s, "focus") for s in want] + [(s, "grid") for s in self.zoom_hd - want]
        for serial, quality in changes:
            if serial != self.grid.focus and streams.running(serial):
                try:
                    streams.start(serial, quality)
                except RuntimeError as e:
                    self.log(f"No se pudo cambiar la calidad de {self.ctrl.label(serial)}: {e}")
        self.zoom_hd = want

    def toggle_enlarge(self, serial):
        """Doble clic en una pantalla: se ve en grande y en calidad alta; los demás quedan en una franja.
        Otro doble clic en la misma la devuelve a la cuadrícula; en otra, agranda esa."""
        grid = self.grid
        grid.enlarged = None if grid.enlarged == serial else serial
        self.set_active(serial)
        grid.layout()

    def toggle_focus(self, serial):
        streams = self.ctrl.streams
        previous = self.grid.focus
        if previous and streams.running(previous) and previous not in self.zoom_hd:
            streams.start(previous, "grid")
        self.grid.focus = None if previous == serial else serial
        if self.grid.focus:
            self.grid.page = self.grid.serials.index(serial) // SCREENS_PER_PAGE
            streams.start(serial, "focus")
        self.grid.layout()

    def set_active(self, serial):
        self.active = serial
        self.show_active()

    def show_active(self, event=None):
        if not self.active:
            self.active_label.config(text="Teléfono activo: ninguno (toca una pantalla)")
            return
        text = f"Teléfono activo: {self.ctrl.label(self.active)}"
        try:
            typing = self.pc_keys_var.get() and self.root.focus_get() is self.grid.canvas
        except KeyError:  # Tk falla con algunos menús desplegables abiertos
            typing = False
        self.active_label.config(text=text + ("  ·  ⌨ el teclado del PC escribe aquí" if typing else ""))

    def gesture_targets(self, serial):
        if not self.sync_var.get():
            return [serial]
        return list(dict.fromkeys([serial] + self.selected()))

    def gesture(self, serial, start, end, held, moved):
        """Clic, pulsación larga o deslizamiento en una pantalla, repetido en los seleccionados."""
        self.set_active(serial)
        targets = self.gesture_targets(serial)
        step = None
        if self.recorder.active:
            step = self.recorder.gesture(self.ctrl.last_size[serial], start, end, held, moved)
            self.update_rec_label()
        if not moved:
            if held >= 0.5:
                action = (self.ctrl.swipe, serial, targets, *start, *start, int(held * 1000))
            else:
                action = (self.ctrl.tap, serial, targets, *start)
        else:
            action = (self.ctrl.swipe, serial, targets, *start, *end, max(80, min(3000, int(held * 1000))))
        if step is not None and self.verified_var.get():
            # Modo verificado: antes del toque se lee qué botón hay bajo el dedo (tarda 1-2 s). Todo pasa
            # por rec_pool, de uno en uno, para que los gestos lleguen en el orden en que se hicieron.
            self.bg(self.note_target, serial, step, action, None if moved else start, pool=self.rec_pool)
        else:
            self.bg(*action, pool=self.key_pool)

    def note_target(self, serial, step, action, point):
        """Guarda en el paso el botón que hay en point (si es un toque) y luego hace el gesto."""
        if point:
            try:
                target = verify.element_at(self.ctrl.elements(serial), *point)
                if target:
                    step["objetivo"] = target
                else:
                    self.events.put(("log", "  (paso sin botón reconocible: se reproducirá por posición)"))
            except Exception as e:
                self.events.put(("log", f"  No se pudo leer la pantalla ({e}): este paso irá por posición"))
        action[0](*action[1:])
