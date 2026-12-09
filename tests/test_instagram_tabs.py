"""Navegación de pestañas ante cambios de posición y toques no registrados."""
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from core.motor import Script, Elemento, NoEncontrado, Detenido

class TabTests(unittest.TestCase):
    def setUp(self):
        self.mod=Script(str(Path(__file__).resolve().parents[1]/'scripts/_ronda_instagram.py')).modulo
        self.tel=Mock()
        # 3-12-2026: abrir_pestana empieza por mostrar_pestanas, que lee la pantalla (leer → tel.ctrl.elements).
        # Aquí las pestañas ya se ven, así que no desliza nada y la prueba sigue siendo sobre el toque.
        lectura=patch.object(self.mod,'leer',return_value=[Elemento(id='profile_tab_icon_view',descripcion='Reels',
                                                                   limites=[100,500,200,560],centro=[150,530])])
        lectura.start();self.addCleanup(lectura.stop)
    def tab(self,y=500,active=False):
        return Elemento(limites=[100,y,200,y+60],centro=[150,y+30],seleccionado=active)
    def test_already_selected_does_not_tap(self):
        self.tel.esperar.return_value=self.tab(active=True)
        self.mod.abrir_pestana(self.tel,'Reels')
        self.tel.tocar.assert_not_called()
    def test_stable_tab_is_tapped_and_confirmed(self):
        tab=self.tab();self.tel.esperar.side_effect=[tab,tab,self.tab(active=True)]
        self.mod.abrir_pestana(self.tel,'Reels')
        self.tel.tocar.assert_called_once_with(tab)
        self.assertTrue(self.tel.esperar.call_args.kwargs['activo'])
    def test_moved_tab_is_relocated_before_tapping(self):
        old,new=self.tab(),self.tab(680)
        self.tel.esperar.side_effect=[old,new,new,new,self.tab(680,True)]
        self.mod.abrir_pestana(self.tel,'Reels')
        self.tel.tocar.assert_called_once_with(new)
    def test_missed_navigation_tap_is_retried_from_fresh_position(self):
        a,b=self.tab(),self.tab(680)
        self.tel.esperar.side_effect=[a,a,NoEncontrado(),b,b,self.tab(680,True)]
        self.mod.abrir_pestana(self.tel,'Reels')
        self.assertEqual([c.args[0] for c in self.tel.tocar.call_args_list],[a,b])
    def test_retries_are_bounded(self):
        def wait(**kw):
            if kw.get('activo'):raise NoEncontrado()
            return self.tab()
        self.tel.esperar.side_effect=wait
        with self.assertRaisesRegex(NoEncontrado,'3 comprobaciones'):
            self.mod.abrir_pestana(self.tel,'Reels')
        self.assertEqual(self.tel.tocar.call_count,3)
    def test_stop_prevents_tap(self):
        self.tel.esperar.return_value=self.tab()
        self.tel.pausa.side_effect=Detenido()
        with self.assertRaises(Detenido):self.mod.abrir_pestana(self.tel,'Reels')
        self.tel.tocar.assert_not_called()

if __name__=='__main__':unittest.main()
