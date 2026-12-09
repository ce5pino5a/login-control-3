"""Pruebas de reproducción sin interacciones con cuentas reales."""
import re
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from PIL import Image, ImageDraw
from core.motor import Script, Elemento, NoEncontrado, Detenido

ROOT = Path(__file__).resolve().parents[1]

class PlaybackTests(unittest.TestCase):
    def setUp(self):
        self.mod = Script(str(ROOT/'scripts/_ronda_instagram.py')).modulo
        self.bar = Elemento(id='scrubber', limites=[0, 0, 200, 8])
        self.play = Elemento(id='clips_pause_button', descripcion='Reproducir', centro=[100, 100])
        self.author = Elemento(id='clips_author_username', texto='warrieta.gomez')
        self.es = [self.bar, self.play, self.author]
        self.tel = Mock()
        self.fila = {'cuenta': 'warrieta.gomez', 'notas': ''}
        self.clock = 0
        self.tel.pausa.side_effect = self.wait

    def wait(self, seconds):
        self.clock += seconds

    def frame(self, progress):
        # 3-12-2026: desde el 23-11 la barra se busca solo en la franja de abajo del control (un video gris
        # encima parecía otra barra). Arriba, «video» de color; abajo, 2 filas de barra: tramo oscuro y avance claro.
        image = Image.new('RGB', (200, 8), (90, 40, 140))
        ImageDraw.Draw(image).rectangle((0, 6, 199, 7), fill=(54, 54, 54))
        if progress:
            ImageDraw.Draw(image).rectangle((0, 6, round(200*progress)-1, 7), fill=(168, 168, 168))
        return image

    def watch(self, frames, limit=10):
        with patch.object(self.mod, 'capturar', side_effect=frames), patch.object(self.mod, 'leer', return_value=self.es), \
             patch.object(self.mod.time, 'monotonic', side_effect=lambda: self.clock):
            self.mod.ver_completo(self.tel, {'limite_reel_segundos':limit}, self.fila, self.es)

    def test_real_saved_bar_is_read(self):
        with Image.open(ROOT/'tests/fixtures/reel_scrubber.png') as image:
            bar = Elemento(limites=[0,0,576,16])
            self.assertAlmostEqual(self.mod.progreso_reel(image, bar),52/576)

    def test_full_loop_from_start(self):
        self.watch([self.frame(x) for x in (0,.2,.7,.96,.03,.03)])
        self.assertEqual(self.fila['reels completos'],1)
        self.tel.ctrl.adb.shell.assert_called_once()

    def test_pause_confirmation_is_required_before_counting(self):
        self.tel.esperar.side_effect=NoEncontrado('pausa aún no confirmada')
        with self.assertRaises(NoEncontrado):
            self.watch([self.frame(x) for x in (0,.7,.96,.03,.03)])
        self.assertNotIn('reels completos',self.fila)
        # Desde el 17-11 el botón se busca en español o en inglés («Reproducir» o «Play»).
        self.tel.esperar.assert_called_once_with(segundos=3,id='clips_pause_button',desc=self.mod.REPRODUCIR,exacto=True)

    def test_partial_start_requires_a_second_loop(self):
        self.watch([self.frame(x) for x in (.2,.95,.03,.6,.96,.02,.02)])
        self.assertEqual(self.fila['reels completos'],1)
        self.assertEqual(self.tel.pausa.call_count,4)

    def test_frozen_video_times_out_without_counting_complete(self):
        self.clock=0
        with patch.object(self.mod,'capturar',return_value=self.frame(.2)), patch.object(self.mod.time,'monotonic',side_effect=lambda:self.clock):
            with self.assertRaisesRegex(NoEncontrado,'límite de espera'):
                self.mod.ver_completo(self.tel,{'limite_reel_segundos':10},self.fila,self.es)
        self.assertNotIn('reels completos',self.fila)
        self.tel.ctrl.adb.shell.assert_called_once()

    def test_stop_still_pauses_video(self):
        self.tel.revisar.side_effect=Detenido()
        with patch.object(self.mod,'capturar',return_value=self.frame(.2)):
            with self.assertRaises(Detenido):
                self.mod.ver_completo(self.tel,{},self.fila,self.es)
        self.tel.ctrl.adb.shell.assert_called_once()
        self.assertNotIn('reels completos',self.fila)

    def test_unreadable_bar_plays_by_time_without_counting_complete(self):
        # Antes del 23-11 una barra ilegible daba error. Desde entonces (videos horizontales de @neofitafer sin
        # barra) se reproduce un tiempo fijo, se pausa solo si sigue la misma pantalla, se anota y no cuenta
        # como reel completo.
        screen = Image.new('RGB', (200, 400), (180, 20, 200))
        with patch.object(self.mod,'capturar',return_value=screen), patch.object(self.mod,'leer',return_value=self.es), \
             patch.object(self.mod.time,'monotonic',side_effect=lambda:self.clock):
            self.mod.ver_completo(self.tel,{},self.fila,self.es)
        self.tel.tocar.assert_called_once_with(self.play, espera=0)
        self.tel.ctrl.adb.shell.assert_called_once()
        self.assertNotIn('reels completos',self.fila)
        self.assertIn('no se pudo leer la barra de progreso del reel: reproducido 30 s',self.fila['notas'])

    def test_default_and_invalid_options(self):
        self.assertFalse(self.mod.PARAMETROS['ver_reel_completo'])
        self.mod.validar(self.mod.PARAMETROS)
        for bad in (0, float('nan'), float('inf'),3601):
            with self.assertRaises(ValueError):
                self.mod.validar({**self.mod.PARAMETROS,'limite_reel_segundos':bad})
        for file in ('ronda_instagram.py','ronda_feed_practica.py'):
            self.assertIn('ver_reel_completo',Script(str(ROOT/'scripts'/file)).parametros)

    def test_routine_author_regex_matches_real_username(self):
        card=Elemento(centro=[20,20])
        self.tel.esperar.return_value=card
        # 3-12-2026: ronda_reels toma las celdas de cuadricula() y, tras tocar, espera a que la pantalla cambie
        # (esperar_cambio compara capturas reales): perfil y luego reel.
        profile, reel = Image.new('RGB',(576,1280),'white'), Image.new('RGB',(576,1280),'black')
        with patch.object(self.mod,'abrir_pestana'), patch.object(self.mod,'cuadricula',return_value=[card]), \
             patch.object(self.mod,'leer',return_value=[]), patch.object(self.mod,'capturar',side_effect=[profile,reel]), \
             patch.object(self.mod,'interactuar',return_value=False),patch.object(self.mod,'ver_completo') as watch:
            self.mod.ronda_reels(self.tel,{'reels_por_cuenta':1},dict(self.fila, **{'reels revisados':0,'notas':''}))
        author_filter=next(call.kwargs['texto'] for call in self.tel.esperar.call_args_list if isinstance(call.kwargs.get('texto'),re.Pattern))
        self.assertIsNotNone(author_filter.fullmatch('warrieta.gomez'))
        self.assertIsNone(author_filter.fullmatch('otra.cuenta'))
        watch.assert_not_called()

if __name__=='__main__': unittest.main()
