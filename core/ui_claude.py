"""Sección Claude: Permisos, Chat y Actividad (auditoría 16 y 21).

3-12-2026 (auditoría 10): parte de app.py; la clase App la hereda. Mismo código que antes."""
from .ui_comun import *  # noqa: F401,F403 (los mismos nombres que tenía app.py)


class ClaudeMixin:
    """Parte de la ventana (App), movida tal cual desde app.py."""

    def build_claude_section(self):
        """3-12-2026 (auditoría 16): Asistente y Claude en una sola sección con subpestañas Permisos · Chat ·
        Actividad. Los controles y lo que hacen son los de antes; solo cambia dónde están."""
        section = ttk.Frame(self.nb)
        self.nb.add(section, text="Claude")
        self.claude_tabs = ttk.Notebook(section, style="Steps.TNotebook")
        self.claude_tabs.pack(fill="both", expand=True, padx=4, pady=(6, 0))
        perms_tab, chat_tab, activity_tab = (ttk.Frame(self.claude_tabs) for _ in range(3))
        self.claude_tabs.add(perms_tab, text="Permisos")
        self.claude_tabs.add(chat_tab, text="Chat")
        self.claude_tabs.add(activity_tab, text="Actividad")
        self.build_claude_tab(perms_tab, activity_tab)
        self.build_assistant_tab(chat_tab)

    def build_assistant_tab(self, tab):
        frame = ttk.LabelFrame(tab, text=f"API de Claude ({assistant.MODEL})")
        frame.pack(fill="x", padx=6, pady=(8, 4))
        self.key_entry = ttk.Entry(frame, show="•")
        self.key_entry.pack(side="left", fill="x", expand=True, padx=4, pady=4)
        self.key_entry.bind("<Return>", lambda e: self.save_key())
        ttk.Button(frame, text="Guardar", command=self.save_key).pack(side="left", padx=2)
        ttk.Button(frame, text="Borrar", command=self.delete_key).pack(side="left", padx=(2, 4))
        self.key_label = ttk.Label(tab, text="Clave: …", style="Hint.TLabel")
        self.key_label.pack(anchor="w", padx=6)

        self.chat = tk.Text(tab, wrap="word", state="disabled", font=(theme.UI_FAMILY, 9), width=50, height=6)
        self.chat.pack(fill="both", expand=True, padx=6, pady=4)
        self.chat.tag_configure("tu", foreground=theme.CHAT["tu"], font=(theme.UI_FAMILY, 9, "bold"))
        self.chat.tag_configure("claude", foreground=theme.CHAT["claude"])
        self.chat.tag_configure("herramienta", foreground=theme.CHAT["herramienta"], font=("Consolas", 8))
        self.chat.tag_configure("error", foreground=theme.CHAT["error"])

        self.prompt = tk.Text(tab, height=3, wrap="word", font=(theme.UI_FAMILY, 9), width=50)
        self.prompt.pack(fill="x", padx=6)
        self.prompt.bind("<Return>", self.on_prompt_enter)
        row = ttk.Frame(tab)
        row.pack(fill="x", padx=6, pady=4)
        self.send_button = ttk.Button(row, text="Enviar", style="Accent.TButton", command=self.send_prompt)
        self.send_button.pack(side="left")
        ttk.Button(row, text="Detener", command=lambda: setattr(self.assistant, "stop_requested", True)
                   ).pack(side="left", padx=4)
        ttk.Button(row, text="Nueva conversación", command=self.new_chat).pack(side="left")
        self.cost_label = ttk.Label(tab, text="Costo de esta conversación: ≈ US$0.00", style="Hint.TLabel")
        self.cost_label.pack(anchor="w", padx=6, pady=(0, 6))
        ttk.Label(tab, text="Enter envía · Mayús+Enter = nueva línea. Usa los mismos permisos que Claude Code "
                  "(subpestaña Permisos) y también puede lanzar y seguir la Ronda completa.",
                  style="Hint.TLabel", wraplength=400).pack(anchor="w", padx=6, pady=(0, 6))

    def build_claude_tab(self, tab, activity):
        # Auditoría 21: los permisos se guardan en config.json al cambiarlos («rutinas» empieza apagado).
        self.claude_on = tk.BooleanVar(value=self.perms["control"])
        self.claude_admin = tk.BooleanVar(value=self.perms["admin"])
        self.claude_rutinas = tk.BooleanVar(value=self.perms["rutinas"])
        ttk.Checkbutton(tab, text="Permitir que Claude maneje los teléfonos", variable=self.claude_on,
                        command=lambda: self.set_claude_perm("control", self.claude_on)
                        ).pack(anchor="w", padx=6, pady=(10, 2))
        ttk.Checkbutton(tab, text="Permitir también instalar APK, enviar archivos y comandos shell",
                        variable=self.claude_admin,
                        command=lambda: self.set_claude_perm("admin", self.claude_admin)
                        ).pack(anchor="w", padx=6, pady=2)
        ttk.Checkbutton(tab, text="Permitir que Claude lance y programe rutinas (Ronda completa)",
                        variable=self.claude_rutinas,
                        command=lambda: self.set_claude_perm("rutinas", self.claude_rutinas)
                        ).pack(anchor="w", padx=6, pady=2)
        ttk.Label(tab, style="Hint.TLabel", wraplength=420, justify="left",
                  text="Las rutinas hacen me gusta, repost y mensajes reales. Sin este permiso, Claude puede ver cómo "
                  "va una rutina y detenerla, pero no lanzarla, programarla ni cambiar perfiles. Los permisos se "
                  "recuerdan al cerrar la ventana.").pack(anchor="w", padx=(26, 6), pady=(0, 4))
        self.bridge_label = ttk.Label(tab, text="")
        self.bridge_label.pack(anchor="w", padx=6, pady=6)

        frame = ttk.LabelFrame(tab, text="Conectar Claude Code (una sola vez)")
        frame.pack(fill="x", padx=6, pady=4)
        python = sys.executable.replace("pythonw.exe", "python.exe")
        server = os.path.join(config.BASE_DIR, "mcp_server.py")
        self.mcp_cmd = f'claude mcp add logincontrol -- "{python}" "{server}"'
        entry = ttk.Entry(frame)
        entry.insert(0, self.mcp_cmd)
        entry.config(state="readonly")
        entry.pack(fill="x", padx=4, pady=4)
        ttk.Button(frame, text="Copiar orden", command=self.copy_mcp_cmd).pack(anchor="e", padx=4, pady=(0, 4))

        ttk.Label(activity, text="Acciones de Claude (Claude Code y el chat):").pack(anchor="w", padx=6, pady=(8, 0))
        self.claude_log = tk.Text(activity, wrap="word", state="disabled", font=("Consolas", 9), width=50, height=6)
        self.claude_log.pack(fill="both", expand=True, padx=6, pady=4)

    def set_claude_perm(self, name, var):
        self.perms[name] = bool(var.get())
        self.remember({f"claude_{name}": self.perms[name]})

    # Asistente (API de Claude)

    def chat_line(self, text, tag):
        self.chat.config(state="normal")
        self.chat.insert("end", text + "\n", tag)
        self.chat.see("end")
        self.chat.config(state="disabled")

    def save_key(self):
        key = self.key_entry.get().strip()
        if not key:
            return
        if not key.startswith("sk-ant-"):
            messagebox.showwarning("Login Control 3.0", "Eso no parece una clave de API de Anthropic (empieza por sk-ant-).")
            return
        try:
            assistant.save_api_key(key)
            source = "guardada en Windows"
        except Exception as e:
            source = f"solo para esta sesión (no se pudo guardar: {e})"
        self.assistant.set_api_key(key)
        self.key_entry.delete(0, "end")
        self.key_label.config(text=f"Clave: {source}")

    def delete_key(self):
        assistant.delete_api_key()
        key, source = assistant.load_api_key()
        self.assistant.client = None
        if key:
            self.assistant.set_api_key(key)
        self.key_label.config(text=f"Clave: {source}")

    def on_prompt_enter(self, event):
        if event.state & 0x0001:  # Mayús+Enter: nueva línea
            return None
        self.send_prompt()
        return "break"

    def send_prompt(self):
        text = self.prompt.get("1.0", "end").strip()
        if not text or str(self.send_button["state"]) == "disabled":
            return
        if self.assistant.client is None:
            messagebox.showinfo("Login Control 3.0", "Pon primero tu clave de API de Anthropic y pulsa Guardar.")
            return
        self.prompt.delete("1.0", "end")
        self.chat_line(f"Tú: {text}", "tu")
        self.send_button.config(state="disabled")
        threading.Thread(target=self.assistant.run, args=(text,), daemon=True).start()

    def new_chat(self):
        if str(self.send_button["state"]) == "disabled":
            messagebox.showinfo("Login Control 3.0", "Espera a que termine o pulsa Detener.")
            return
        self.assistant.reset()
        self.chat.config(state="normal")
        self.chat.delete("1.0", "end")
        self.chat.config(state="disabled")
        self.cost_label.config(text="Costo de esta conversación: ≈ US$0.00")

    def on_assistant_event(self, kind, data):
        if kind == "texto":
            self.chat_line(f"Claude: {data}", "claude")
        elif kind == "herramienta":
            name, args = data
            text = json.dumps(args, ensure_ascii=False)
            self.chat_line(f"  → {name} {text if len(text) < 120 else text[:117] + '…'}", "herramienta")
        elif kind == "error":
            self.chat_line(data, "error")
        elif kind == "uso":
            self.cost_label.config(text=f"Costo de esta conversación: ≈ US${self.assistant.total_cost:.2f}")
        elif kind == "fin":
            self.send_button.config(state="normal")
            self.chat_line("", "claude")

    # Claude

    def copy_mcp_cmd(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.mcp_cmd)
        self.log("Orden copiada. Pégala en una terminal donde tengas Claude Code.")
