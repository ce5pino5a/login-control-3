package co.logincontrol.practica;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Bundle;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;
import java.util.Random;

/**
 * Feed de Práctica: una red social de mentira para aprender a escribir scripts de automatización.
 *
 * No usa internet ni cuentas reales: todo vive en este teléfono (SharedPreferences). Tiene lo que un
 * script tiene que saber manejar: buscar una cuenta, pestañas, elementos fijados, botones que se
 * activan y desactivan (tocar dos veces "Me gusta" lo quita), publicaciones sin repost y un aviso de
 * "Acción bloqueada" que se puede encender para practicar el manejo de errores.
 *
 * Los botones llevan descripción (contentDescription) y estado (selected), así los encuentra
 * uiautomator y el motor de scripts de Login Control.
 */
public class MainActivity extends Activity {
    static final String[] CUENTAS = {"demo_ana", "demo_beto", "demo_carla", "demo_dario", "demo_elena", "demo_fede"};
    static final int REELS = 8;
    static final int PUBLICACIONES = 6;
    static final int COLOR_FONDO = Color.rgb(250, 250, 250);
    static final int COLOR_ACENTO = Color.rgb(79, 140, 255);

    SharedPreferences datos;
    final Random azar = new Random();
    LinearLayout raiz;

    // Dónde está el usuario: inicio → buscar → perfil → detalle.
    String pantalla = "inicio";
    String cuenta = "";
    String pestana = "reels";
    int item = -1;
    String busqueda = "";

    @Override
    protected void onCreate(Bundle guardado) {
        super.onCreate(guardado);
        datos = getSharedPreferences("feed", MODE_PRIVATE);
        if (!datos.getBoolean("sembrado", false)) {
            sembrar();
        }
        if (guardado != null) {
            pantalla = guardado.getString("pantalla", "inicio");
            cuenta = guardado.getString("cuenta", "");
            pestana = guardado.getString("pestana", "reels");
            item = guardado.getInt("item", -1);
            busqueda = guardado.getString("busqueda", "");
        }
        raiz = new LinearLayout(this);
        raiz.setOrientation(LinearLayout.VERTICAL);
        raiz.setPadding(32, 48, 32, 32);
        raiz.setBackgroundColor(COLOR_FONDO);
        setContentView(raiz);
        mostrar();
    }

    @Override
    protected void onSaveInstanceState(Bundle estado) {
        super.onSaveInstanceState(estado);
        estado.putString("pantalla", pantalla);
        estado.putString("cuenta", cuenta);
        estado.putString("pestana", pestana);
        estado.putInt("item", item);
        estado.putString("busqueda", busqueda);
    }

    @Override
    public void onBackPressed() {
        switch (pantalla) {
            case "detalle":
                ir("perfil");
                break;
            case "perfil":
                ir("buscar");
                break;
            case "buscar":
                ir("inicio");
                break;
            default:
                super.onBackPressed();
        }
    }

    // ---------- Datos de mentira ----------

    /** Estado inicial: las publicaciones más viejas ya tienen me gusta y repost, como tras una ronda anterior. */
    void sembrar() {
        SharedPreferences.Editor e = datos.edit().clear();
        for (int a = 0; a < CUENTAS.length; a++) {
            String c = CUENTAS[a];
            int desde = 3 + a % 3;  // a partir de este reel, ya hechos
            for (int i = desde; i < REELS; i++) {
                e.putBoolean(clave("like", c, "reels", i), true);
                if (repostPermitido(c, "reels", i)) {
                    e.putBoolean(clave("repost", c, "reels", i), true);
                }
            }
            for (int i = 2; i < PUBLICACIONES; i++) {
                e.putBoolean(clave("like", c, "pub", i), true);
                if (repostPermitido(c, "pub", i)) {
                    e.putBoolean(clave("repost", c, "pub", i), true);
                }
            }
        }
        e.putBoolean("sembrado", true).apply();
    }

    static String clave(String accion, String c, String tipo, int i) {
        return accion + ":" + c + ":" + tipo + ":" + i;
    }

    static int indiceCuenta(String c) {
        for (int a = 0; a < CUENTAS.length; a++) {
            if (CUENTAS[a].equals(c)) {
                return a;
            }
        }
        return 0;
    }

    /** Algunas cuentas tienen un elemento viejo fijado arriba: el script debe saltarlo. */
    static boolean fijado(String c, String tipo, int i) {
        int a = indiceCuenta(c);
        if (tipo.equals("reels")) {
            return a % 2 == 0 && i == 5;
        }
        return a % 3 == 0 && i == 3;
    }

    static boolean repostPermitido(String c, String tipo, int i) {
        return (indiceCuenta(c) + i + (tipo.equals("reels") ? 0 : 2)) % 7 != 3;
    }

    /** Tipo de una publicación del feed: los videos ya son reels, el script debe saltarlos. */
    static String tipoPublicacion(String c, int i) {
        String[] tipos = {"video", "foto", "carrusel"};
        return tipos[(i + indiceCuenta(c)) % 3];
    }

    /** Orden en pantalla: primero los fijados, luego del más nuevo (0) al más viejo. */
    static List<Integer> orden(String c, String tipo) {
        int total = tipo.equals("reels") ? REELS : PUBLICACIONES;
        List<Integer> lista = new ArrayList<>();
        for (int i = 0; i < total; i++) {
            if (fijado(c, tipo, i)) {
                lista.add(i);
            }
        }
        for (int i = 0; i < total; i++) {
            if (!fijado(c, tipo, i)) {
                lista.add(i);
            }
        }
        return lista;
    }

    boolean activo(String accion) {
        return datos.getBoolean(clave(accion, cuenta, pestana, item), false);
    }

    int contar(String accion) {
        int n = 0;
        for (String k : datos.getAll().keySet()) {
            if (k.startsWith(accion + ":") && datos.getBoolean(k, false)) {
                n++;
            }
        }
        return n;
    }

    // ---------- Pantallas ----------

    void ir(String destino) {
        pantalla = destino;
        mostrar();
    }

    void mostrar() {
        raiz.removeAllViews();
        switch (pantalla) {
            case "buscar":
                pantallaBuscar();
                break;
            case "perfil":
                pantallaPerfil();
                break;
            case "detalle":
                pantallaDetalle();
                break;
            default:
                pantallaInicio();
        }
    }

    void pantallaInicio() {
        raiz.addView(titulo("Feed de Práctica"));
        raiz.addView(texto("App de laboratorio para practicar scripts. No usa internet ni cuentas reales: "
                + "todo queda en este teléfono.", 15, Color.GRAY));
        raiz.addView(boton("🔍  Buscar", "Buscar", v -> ir("buscar")));

        final CheckBox bloqueos = new CheckBox(this);
        bloqueos.setText("Simular \"Acción bloqueada\" de vez en cuando");
        bloqueos.setContentDescription("Simular bloqueos");
        bloqueos.setChecked(datos.getBoolean("bloqueos", false));
        bloqueos.setOnCheckedChangeListener((b, marcado) -> datos.edit().putBoolean("bloqueos", marcado).apply());
        raiz.addView(bloqueos, ancho());

        raiz.addView(texto("Me gusta dados: " + contar("like") + "   ·   Reposts: " + contar("repost"), 15, Color.DKGRAY));
        raiz.addView(boton("Reiniciar datos", "Reiniciar datos", v -> new AlertDialog.Builder(this)
                .setTitle("¿Reiniciar datos?")
                .setMessage("Vuelve al estado inicial: las publicaciones viejas con me gusta y repost, las nuevas sin nada.")
                .setPositiveButton("Reiniciar", (d, w) -> {
                    sembrar();
                    mostrar();
                })
                .setNegativeButton("Cancelar", null)
                .show()));
        raiz.addView(texto("Cuentas de práctica: " + String.join(", ", CUENTAS), 13, Color.GRAY));
    }

    void pantallaBuscar() {
        raiz.addView(titulo("Buscar"));
        final EditText campo = new EditText(this);
        campo.setHint("Buscar cuenta");
        campo.setContentDescription("Campo de búsqueda");
        campo.setSingleLine(true);
        campo.setText(busqueda);
        raiz.addView(campo, ancho());

        final LinearLayout resultados = new LinearLayout(this);
        resultados.setOrientation(LinearLayout.VERTICAL);
        raiz.addView(resultados, ancho());
        llenarResultados(resultados);

        campo.addTextChangedListener(new AlEscribir(resultados));
        raiz.addView(boton("← Volver", "Volver", v -> ir("inicio")));
    }

    /** Actualiza los resultados con cada letra. */
    class AlEscribir implements TextWatcher {
        final LinearLayout resultados;

        AlEscribir(LinearLayout resultados) {
            this.resultados = resultados;
        }

        @Override
        public void beforeTextChanged(CharSequence s, int start, int count, int after) {
        }

        @Override
        public void onTextChanged(CharSequence s, int start, int before, int count) {
        }

        @Override
        public void afterTextChanged(Editable s) {
            busqueda = s.toString().trim().replace("@", "");
            llenarResultados(resultados);
        }
    }

    void llenarResultados(LinearLayout resultados) {
        resultados.removeAllViews();
        if (busqueda.isEmpty()) {
            return;
        }
        for (final String c : CUENTAS) {
            if (c.contains(busqueda.toLowerCase())) {
                resultados.addView(boton("@" + c, "Cuenta " + c, v -> {
                    cuenta = c;
                    pestana = "reels";
                    ir("perfil");
                }));
            }
        }
        if (resultados.getChildCount() == 0) {
            resultados.addView(texto("Sin resultados", 15, Color.GRAY));
        }
    }

    void pantallaPerfil() {
        raiz.addView(titulo("@" + cuenta));
        LinearLayout pestanas = new LinearLayout(this);
        pestanas.setOrientation(LinearLayout.HORIZONTAL);
        pestanas.addView(botonPestana("▶ Reels", "Pestaña Reels", "reels"), mitad());
        pestanas.addView(botonPestana("▦ Publicaciones", "Pestaña Publicaciones", "pub"), mitad());
        raiz.addView(pestanas, ancho());

        ScrollView desplazable = new ScrollView(this);
        LinearLayout lista = new LinearLayout(this);
        lista.setOrientation(LinearLayout.VERTICAL);
        desplazable.addView(lista);
        for (final int i : orden(cuenta, pestana)) {
            String nombre;
            String desc;
            if (pestana.equals("reels")) {
                nombre = "Reel " + (i + 1);
                desc = (fijado(cuenta, pestana, i) ? "Reel fijado " : "Reel ") + (i + 1);
            } else {
                nombre = "Publicación " + (i + 1) + " · " + tipoPublicacion(cuenta, i);
                desc = (fijado(cuenta, pestana, i) ? "Publicación fijada " : "Publicación ") + (i + 1)
                        + " " + tipoPublicacion(cuenta, i);
            }
            String fecha = "hace " + (i + 1) * 3 + " h";
            String etiqueta = (fijado(cuenta, pestana, i) ? "📌 " : "") + nombre + "   ·   " + fecha;
            lista.addView(boton(etiqueta, desc, v -> {
                item = i;
                ir("detalle");
            }));
        }
        raiz.addView(desplazable, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        raiz.addView(boton("← Volver", "Volver", v -> ir("buscar")));
    }

    void pantallaDetalle() {
        boolean esReel = pestana.equals("reels");
        String tipo = esReel ? "video" : tipoPublicacion(cuenta, item);
        raiz.addView(titulo("@" + cuenta + " · " + (esReel ? "Reel " : "Publicación ") + (item + 1)));

        TextView contenido = texto(tipo.equals("video") ? "▶  video" : (tipo.equals("foto") ? "🖼  foto" : "🖼🖼  carrusel"),
                26, Color.WHITE);
        contenido.setGravity(Gravity.CENTER);
        contenido.setContentDescription("Contenido " + tipo);
        int[] colores = {Color.rgb(192, 108, 104), Color.rgb(104, 150, 192), Color.rgb(120, 170, 110),
                Color.rgb(170, 120, 190)};
        contenido.setBackgroundColor(colores[(indiceCuenta(cuenta) + item) % colores.length]);
        raiz.addView(contenido, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        LinearLayout acciones = new LinearLayout(this);
        acciones.setOrientation(LinearLayout.HORIZONTAL);
        boolean like = activo("like");
        Button botonLike = boton(like ? "♥  Te gusta" : "♡  Me gusta", "Me gusta", v -> alternar("like"));
        botonLike.setSelected(like);
        if (like) {
            botonLike.setTextColor(Color.rgb(220, 40, 60));
        }
        acciones.addView(botonLike, mitad());

        Button botonRepost;
        if (repostPermitido(cuenta, pestana, item)) {
            boolean repost = activo("repost");
            botonRepost = boton(repost ? "⟲  Reposteado" : "⟲  Repost", "Repost", v -> alternar("repost"));
            botonRepost.setSelected(repost);
            if (repost) {
                botonRepost.setTextColor(COLOR_ACENTO);
            }
        } else {
            botonRepost = boton("Repost no disponible", "Repost no disponible", null);
            botonRepost.setEnabled(false);
        }
        acciones.addView(botonRepost, mitad());
        raiz.addView(acciones, ancho());
        raiz.addView(boton("← Volver", "Volver", v -> ir("perfil")));
    }

    /** Como en una red real: tocar de nuevo deshace. El script tiene que mirar el estado antes de tocar. */
    void alternar(String accion) {
        if (datos.getBoolean("bloqueos", false) && azar.nextInt(10) == 0) {
            new AlertDialog.Builder(this)
                    .setTitle("Acción bloqueada")
                    .setMessage("Inténtalo más tarde. (Simulación del laboratorio: no se guardó nada.)")
                    .setPositiveButton("Aceptar", null)
                    .show();
            return;
        }
        String k = clave(accion, cuenta, pestana, item);
        datos.edit().putBoolean(k, !datos.getBoolean(k, false)).apply();
        mostrar();
    }

    // ---------- Piezas de interfaz ----------

    TextView titulo(String t) {
        TextView v = texto(t, 24, Color.BLACK);
        v.setTypeface(Typeface.DEFAULT_BOLD);
        v.setPadding(0, 0, 0, 24);
        return v;
    }

    TextView texto(String t, int tamano, int color) {
        TextView v = new TextView(this);
        v.setText(t);
        v.setTextSize(tamano);
        v.setTextColor(color);
        v.setPadding(0, 12, 0, 12);
        return v;
    }

    Button boton(String texto, String descripcion, View.OnClickListener accion) {
        Button b = new Button(this);
        b.setText(texto);
        b.setAllCaps(false);
        b.setContentDescription(descripcion);
        if (accion != null) {
            b.setOnClickListener(accion);
        }
        b.setLayoutParams(ancho());
        return b;
    }

    Button botonPestana(String texto, String descripcion, final String cual) {
        Button b = boton(texto, descripcion, v -> {
            pestana = cual;
            ir("perfil");
        });
        boolean actual = pestana.equals(cual);
        b.setSelected(actual);
        b.setTypeface(actual ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT);
        return b;
    }

    static LinearLayout.LayoutParams ancho() {
        return new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
    }

    static LinearLayout.LayoutParams mitad() {
        return new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
    }
}
