"""Regresiones del lector actual de accesibilidad."""
import importlib.util
import unittest
from unittest.mock import Mock, patch
from core.adb import Adb

XML='<hierarchy><node text="nuevo" /></hierarchy>'
# 3-12-2026: el lector en vivo usa uiautomator2/adbutils, que tiene el Python de la ventana (.venv-local-<PC>) pero
# no .venv. Sin ellos estas pruebas se saltan con el motivo, en vez de fallar (probar_todo.bat usa el de la ventana).
CON_LECTOR_EN_VIVO=all(importlib.util.find_spec(m) for m in ('uiautomator2','adbutils'))
SIN_LECTOR='falta uiautomator2/adbutils: corre las pruebas con el Python de la ventana (probar_todo.bat)'

class UIReaderTests(unittest.TestCase):
    def setUp(self):
        self.adb=Adb('adb')

    def test_normal_reader_does_not_start_fallback(self):
        with patch.object(self.adb,'_ui_dump_native',return_value=XML),patch.object(self.adb,'_ui_dump_live') as live:
            self.assertEqual(self.adb.ui_dump('a'),XML)
        live.assert_not_called()

    def test_idle_error_uses_live_reader(self):
        with patch.object(self.adb,'_ui_dump_native',side_effect=RuntimeError('ERROR: could not get idle state.')),patch.object(self.adb,'_ui_dump_live',return_value=XML) as live:
            self.assertEqual(self.adb.ui_dump('a'),XML)
        live.assert_called_once_with('a')

    def test_native_failure_with_empty_output_uses_fresh_live_reader(self):
        with patch.object(self.adb,'_ui_dump_native',side_effect=RuntimeError('uiautomator no pudo leer la pantalla')),patch.object(self.adb,'_ui_dump_live',return_value=XML) as live:
            self.assertEqual(self.adb.ui_dump('a'),XML)
        live.assert_called_once_with('a')

    def test_unrelated_error_does_not_start_service(self):
        with patch.object(self.adb,'_ui_dump_native',side_effect=RuntimeError('device offline')),patch.object(self.adb,'_ui_dump_live') as live:
            with self.assertRaisesRegex(RuntimeError,'offline'): self.adb.ui_dump('a')
        live.assert_not_called()

    @unittest.skipUnless(CON_LECTOR_EN_VIVO, SIN_LECTOR)
    def test_live_reader_is_reused_and_never_returns_cached_xml(self):
        device=Mock()
        device.dump_hierarchy.side_effect=[XML,'<hierarchy><node text="otro" /></hierarchy>']
        self.adb._ui_clients['a']=device
        with patch.object(self.adb,'_ui_dump_native') as native:
            self.assertEqual(self.adb.ui_dump('a'),XML)
            self.assertIn('otro',self.adb.ui_dump('a'))
        native.assert_not_called()
        self.assertEqual(device.dump_hierarchy.call_count,2)

    def test_empty_or_invalid_live_hierarchy_is_rejected(self):
        device=Mock();self.adb._ui_clients['a']=device
        for bad in ('<hierarchy/>','<error/>','not xml'):
            device.dump_hierarchy.return_value=bad
            with self.assertRaises(RuntimeError): self.adb.ui_dump('a')

    @unittest.skipUnless(CON_LECTOR_EN_VIVO, SIN_LECTOR)
    def test_connects_to_owning_adb_server(self):
        device=Mock();device.dump_hierarchy.return_value=XML
        self.adb.owner['a']=5038
        with patch('adbutils.AdbClient') as client,patch('uiautomator2.connect',return_value=device) as connect:
            self.assertEqual(self.adb._ui_dump_live('a'),XML)
        client.assert_called_once_with(host='127.0.0.1',port=5038)
        connect.assert_called_once_with(client.return_value.device.return_value)
        device.jsonrpc.setConfigurator.assert_called_once_with({'waitForIdleTimeout':0,'waitForSelectorTimeout':0})

    def test_close_stops_owned_service(self):
        device=Mock();self.adb._ui_clients['a']=device
        self.adb.close()
        device.stop_uiautomator.assert_called_once_with(wait=False)
        self.assertFalse(self.adb._ui_clients)

if __name__=='__main__': unittest.main()
