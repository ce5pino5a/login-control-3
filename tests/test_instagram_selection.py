"""Selección de publicaciones y alcance de los controles, sin acciones reales."""
import copy
import queue
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from PIL import Image, ImageDraw
from core import config
from core.motor import Script, Elemento, NoEncontrado, Detenido

ROOT=Path(__file__).resolve().parents[1]
def element(id,y1,y2,desc='',text='',x1=0,x2=300):
    return Elemento(id=id,limites=[x1,y1,x2,y2],centro=[(x1+x2)//2,(y1+y2)//2],descripcion=desc,texto=text)

class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.mod=Script(str(ROOT/'scripts/_ronda_instagram.py')).modulo
        self.tel=Mock()
        self.fila={'cuenta':'ana','notas':'','reels revisados':0}
        self.params={**self.mod.PARAMETROS,'cuentas':['ana'],'seleccion_posts':'Recorrer y elegir al azar','posts_a_ver':2}

    def scene(self,owner='ana',offset=0,color='red',same_date=False):
        es=[element('row_feed_profile_header',100+offset,150+offset,desc=f'{owner} publicó un photo el 2 de mayo'),
            element('row_feed_photo_profile_name',100+offset,130+offset,text=owner),
            element('row_feed_photo_imageview',150+offset,450+offset,desc='Foto, 99 Me gusta'),
            element('row_feed_button_like',470+offset,500+offset,desc='Me gusta',x2=40),
            element('',470+offset,500+offset,desc='Repost',x1=60,x2=100)]
        image=Image.new('RGB',(300,900),'black')
        ImageDraw.Draw(image).rectangle((0,150+offset,299,449+offset),fill=color)
        return es,image

    def post(self,key):
        return {'clave':key,'cabecera':key,'repost':True,'elementos':[]}

    def walk(self,scenes,chosen='a',interact=None):
        p=self.mod
        with patch.object(p,'abrir_pestana'),patch.object(p,'tarjetas',return_value=[element('image_button',100,400,desc='Foto de ana')]), \
             patch.object(p,'leer',return_value=[]),patch.object(p,'capturar',return_value=Image.new('RGB',(300,900))), \
             patch.object(p,'posts_visibles',side_effect=scenes),patch.object(p,'alinear_cabecera',return_value=False), \
             patch.object(p.random,'choice',return_value=chosen),patch.object(p,'interactuar',side_effect=interact or (lambda *a:False)) as action:
            p.recorrer_posts(self.tel,self.params,self.fila)
        return action

    def test_controls_from_other_author_are_never_in_scope(self):
        first,image=self.scene()
        other,_=self.scene('otro',offset=500)
        posts=self.mod.posts_visibles(first+other,image,'ana')
        self.assertEqual(len(posts),1)
        self.assertEqual(len([e for e in posts[0]['elementos'] if e.id=='row_feed_button_like']),1)
        self.assertTrue(all(e.centro[1]<600 for e in posts[0]['elementos']))

    def test_same_photo_keeps_identity_after_scrolling_and_counter_change(self):
        es,image=self.scene();key=self.mod.posts_visibles(es,image,'ana')[0]['clave']
        moved,im2=self.scene(offset=80)
        moved[2]['descripcion']='Foto, 100 Me gusta'
        self.assertEqual(key,self.mod.posts_visibles(moved,im2,'ana')[0]['clave'])

    def test_different_photos_on_same_date_have_different_identity(self):
        es,a=self.scene(color='red');_,b=self.scene(color='blue')
        self.assertNotEqual(self.mod.posts_visibles(es,a,'ana')[0]['clave'],self.mod.posts_visibles(es,b,'ana')[0]['clave'])

    def test_transient_note_over_lower_left_does_not_change_identity(self):
        es,image=self.scene()
        key=self.mod.posts_visibles(es,image,'ana')[0]['clave']
        ImageDraw.Draw(image).rectangle((0,310,130,449),fill='green')
        self.assertEqual(key,self.mod.posts_visibles(es,image,'ana')[0]['clave'])

    def test_wrong_owner_incomplete_and_video_are_excluded(self):
        es,image=self.scene('otro');self.assertFalse(self.mod.posts_visibles(es,image,'ana'))
        es,image=self.scene();es[0]['descripcion']='ana publicó un video'
        self.assertFalse(self.mod.posts_visibles(es,image,'ana'))
        es,image=self.scene();es=[e for e in es if e.id!='row_feed_button_like']
        self.assertFalse(self.mod.posts_visibles(es,image,'ana'))

    def test_browse_then_relocate_and_interact_with_exactly_one_post(self):
        checks=[]
        def action(tel,p,fila,tipo):
            checks.append((tel._instagram_feed_objetivo,tipo))
            return False
        act=self.walk([[self.post('a')],[self.post('b')],[self.post('b')],[self.post('a')]],interact=action)
        self.assertEqual(self.fila['posts vistos'],2)
        self.assertEqual(self.fila['post elegido'],1)
        self.assertEqual(checks,[('a','feed')])
        act.assert_called_once()
        self.assertIsNone(self.tel._instagram_feed_objetivo)
        self.assertIn(unittest.mock.call('arriba'),self.tel.deslizar.call_args_list)
        self.assertIn(unittest.mock.call('abajo'),self.tel.deslizar.call_args_list)

    def test_random_choice_can_select_the_last_post(self):
        checks=[]
        def action(tel,p,fila,tipo):
            checks.append(tel._instagram_feed_objetivo)
            return False
        self.walk([[self.post('a')],[self.post('b')],[self.post('b')]],chosen='b',interact=action)
        self.assertEqual(checks,['b'])
        self.assertEqual(self.fila['post elegido'],2)

    def test_end_of_profile_chooses_among_actual_posts(self):
        self.mod.huella_feed=Mock(return_value=())
        act=self.walk([[self.post('a')]]*4)
        self.assertEqual(self.fila['posts vistos'],1)
        self.assertIn('1 de 2',self.fila['notas'])
        act.assert_called_once()

    def test_no_eligible_post_never_touches_like_or_repost(self):
        p=self.mod
        with patch.object(p,'abrir_pestana'),patch.object(p,'tarjetas',return_value=[element('image_button',100,400,desc='Foto de ana')]), \
             patch.object(p,'leer',return_value=[]),patch.object(p,'capturar',return_value=Image.new('RGB',(300,900))), \
             patch.object(p,'posts_visibles',return_value=[]),patch.object(p,'alinear_cabecera',return_value=False),patch.object(p,'interactuar') as action:
            with self.assertRaises(NoEncontrado):p.recorrer_posts(self.tel,self.params,self.fila)
        action.assert_not_called()

    def test_lost_selected_post_never_interacts_with_a_different_one(self):
        self.mod.huella_feed=Mock(side_effect=range(200))
        action=Mock()
        with self.assertRaises(NoEncontrado):
            self.walk([[self.post('a')],[self.post('b')]]+[[self.post('b')]]*40,interact=action)
        action.assert_not_called()
        self.assertNotEqual(self.fila.get('feed'),'hecho')

    def test_stop_prevents_further_scrolling_or_interaction(self):
        self.tel.revisar.side_effect=Detenido()
        with self.assertRaises(Detenido):self.walk([])
        self.tel.deslizar.assert_not_called()

    def test_random_reels_use_sample_without_repeating_positions(self):
        p=self.mod;cards=[element('preview_clip_thumbnail',i*160,(i+1)*160) for i in range(3)]
        # 3-12-2026: las celdas salen de cuadricula() y, tras cada toque, esperar_cambio necesita ver otra pantalla
        # (perfil → reel) antes de pausar: dos reels, dos pares de capturas.
        profile,reel=Image.new('RGB',(300,900),'white'),Image.new('RGB',(300,900),'black')
        with patch.object(p,'abrir_pestana'),patch.object(p,'leer',return_value=[]),patch.object(p,'cuadricula',return_value=cards), \
             patch.object(p,'capturar',side_effect=[profile,reel,profile,reel]),patch.object(p,'interactuar',return_value=False), \
             patch.object(p.random,'sample',return_value=[2,0]) as sample:
            p.ronda_reels(self.tel,{**self.params,'reels_por_cuenta':2,'seleccion_reels':'Al azar (visibles)'},self.fila)
        sample.assert_called_once_with(range(3),2)
        chosen=[c.args[0] for c in self.tel.tocar.call_args_list if isinstance(c.args[0],dict)]
        self.assertEqual(chosen,[cards[2],cards[0]])

    def test_invalid_selection_and_counts_are_rejected(self):
        for update in ({'seleccion_posts':'cualquiera'},{'seleccion_reels':'cualquiera'},{'posts_a_ver':0},{'posts_a_ver':31},{'posts_a_ver':2.5}):
            with self.assertRaises(ValueError):self.mod.validar({**self.params,**update})
        self.mod.validar(self.mod.PARAMETROS)

    def test_dropdown_selection_is_saved_and_restored(self):
        import tkinter as tk
        import tempfile
        from tkinter import ttk
        from core import theme
        from core.ui_scripts import ScriptsTab
        base=ROOT/'.preparacion-pruebas/tests';base.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base) as temp:
            root=tk.Tk();root.withdraw()
            try:
                theme.apply(root)
                cfg=config.load();cfg['script_settings_file']=str(Path(temp)/'settings.json')
                app=SimpleNamespace(root=root,nb=ttk.Notebook(root),cfg=cfg,ctrl=Mock(),scroll_tabs=[],
                                    log=Mock(),closing=False,events=queue.Queue())
                panel=ScriptsTab(app)
                panel.combo.set('Ronda Instagram');panel.show_script()
                widget=panel.campos['seleccion_posts'][0]
                self.assertIsInstance(widget,ttk.Combobox)
                self.assertEqual(str(widget['state']),'readonly')
                widget.set('Recorrer y elegir al azar')
                panel.campos['seleccion_reels'][0].set('Al azar (visibles)')
                panel.save_current();panel.show_script()
                self.assertEqual(panel.read_params()['seleccion_posts'],'Recorrer y elegir al azar')
                self.assertEqual(panel.read_params()['seleccion_reels'],'Al azar (visibles)')
            finally:root.destroy()

    def test_both_wrappers_expose_dropdown_choices(self):
        for filename in ('ronda_instagram.py','ronda_feed_practica.py'):
            script=Script(str(ROOT/'scripts'/filename))
            # 24-11-2026: «Las más recientes (me gusta a cada una)» sustituye a «Primera publicación».
            self.assertEqual(script.opciones['seleccion_posts'],
                             ('Las más recientes (me gusta a cada una)','Recorrer y elegir al azar'))
            self.assertEqual(len(script.opciones['seleccion_reels']),2)

if __name__=='__main__':unittest.main()
