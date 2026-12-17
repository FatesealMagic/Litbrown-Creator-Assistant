"""
  " SPDX-License-Identifier: AGPL-3.0-or-later
  "
  " Litbrown Creator Assistant
  " Automation Software for Magic: the Gathering Online (TM) Content Creators
  " Copyright (C) 2026 Reid Litbrown
  "
  " This program is free software: you can redistribute it and/or modify
  " it under the terms of the GNU Affero General Public License as published
  " by the Free Software Foundation, either version 3 of the License, or
  " (at your option) any later version.
  "
  " This program is distributed in the hope that it will be useful,
  " but WITHOUT ANY WARRANTY; without even the implied warranty of
  " MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
  " GNU Affero General Public License for more details.
  "
  " You should have received a copy of the GNU Affero General Public License
  " along with this program.  If not, see <https://www.gnu.org/licenses/>.
  "
  """

import base64
import ctypes
import sys

from loguru import logger
import pynput

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWebEngineWidgets import *
from PySide6.QtWidgets import *

from ...Assets import Assets
from ...Config import Config
from ...I18n import I18n
from ...Settings import Settings
from ...Util import Util

from ..LCAComboBox import LCAComboBox
from ..LCALabel import LCALabel
from ..LCAMainWindow import LCAMainWindow
from ..LCAPluginWidget import LCAPluginWidget
from ..LCAPopupMessage import LCAPopupMessage
from ..LCASeparator import LCASeparator
from ...common.LCAPluginManager import LCAPluginManager
from ...common.LCAProjectState import LCAProjectState
from ...common.LCAKeySequence import LCAKeySequence
from ...integrations.LCAIntegrationErrors import *
from ...models.LCAProjectFileModel import LCAProjectFileModel
from ...threads.LCAWorkerThread import LCAWorkerThread
from ...threads.multicast.LCAMFoobarControllerTaskThread import LCAMFoobarControllerTaskThread
from ...threads.multicast.LCAMMtgosdkObserveTaskThread import LCAMMtgosdkObserveTaskThread
from ...threads.multicast.LCAMObsRecordPuppeteerWorkerObject import LCAMObsRecordPuppeteerWorkerObject
from ...threads.multicast.LCAMTwitchInitializationTaskThread import LCAMTwitchInitializationTaskThread

class LCAMMainWindow (LCAMainWindow):

	class _Hotkey (QObject):
		pressed = Signal(str)
	hotkey = _Hotkey()

	__project: LCAProjectFileModel
	
	__id_label: LCALabel
	__segment_cbo: LCAComboBox
	__startstop_btn: QPushButton
	__status_lbl: LCALabel
	__plugins_menu: QMenu

	__obs_thread: LCAWorkerThread[LCAMObsRecordPuppeteerWorkerObject]
	__mtgosdk_thread: LCAMMtgosdkObserveTaskThread
	__foobar_thread: LCAMFoobarControllerTaskThread
	__twitch_thread: LCAMTwitchInitializationTaskThread

	__BUTTONS_STYLESHEET = 'font-size: 13pt; font-weight: bold; padding: 0.3em;'
	
	def _initialize_window (self) -> None:
		if len(sys.argv) <= 2:
			LCAPopupMessage.error(I18n(self).errors.need_slug)
			sys.exit()
		self.__status_lbls = {}
		self.__project = LCAProjectFileModel.from_slug(sys.argv[2])
		self.__initialize_project_state()
		self.__setup_obs_thread()
		self.__setup_mtgosdk_thread()
		self.__setup_foobar_thread()
		self.__setup_twitch_thread()
		self.__setup_keyboard_hotkey_signals()
		self.__setup_keyboard_hotkeys()
		self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
		self.setWindowIcon(Assets.QIcon('icons/multicast.ico'))
		self.setWindowTitle(f'{I18n(self).title} | {Settings().series_from_id(self.__project.series_id).name} #{self.__project.entry_number}')
		self.__set_docking_behaviors()
		if profile := Settings().tools.multicast.profile.get(self.__project.series_id, None):
			for plugin in profile.loaded_plugins:
				self.__load_and_dock_plugin(plugin)
			self.restoreGeometry(profile.geometry)
			self.restoreState(profile.state)
		self.setEnabled(False)

	def __initialize_project_state (self) -> None:
		try:
			with LCAProjectState(self.__project) as state:
				state.set_behaviors(
					obs_recording = False,
					writing_to_disk = True,
					ws_broadcasting = True,
				)
		except RuntimeError:
			LCAPopupMessage.error(I18n(self).errors.state_server_already_running)
			sys.exit()

	def __setup_obs_thread (self) -> None:
		self.__obs_thread = LCAWorkerThread(LCAMObsRecordPuppeteerWorkerObject())
		self.obs().on_connected.connect(self.__slot_obs_connected)
		self.obs().on_scene_changed.connect(self.__slot_obs_on_scene_changed)
		self.obs().on_active_toggled.connect(self.__slot_obs_on_active_toggled)

	def __setup_mtgosdk_thread (self, e: Exception | None = None) -> None:
		if isinstance(e, LCAIntegrationNotInitializedError):
			self.__update_integration_status('mtgosdk', False)
			return
		self.__update_integration_status('mtgosdk', None)
		self.__mtgosdk_thread = LCAMMtgosdkObserveTaskThread()
		self.__mtgosdk_thread.error.connect(lambda _ : self.__update_integration_status('mtgosdk', False))
		self.__mtgosdk_thread.update.connect(lambda _ : self.__update_integration_status('mtgosdk', True))
		self.__mtgosdk_thread.start()

	def __setup_foobar_thread (self, e: Exception | None = None) -> None:
		if isinstance(e, LCAIntegrationNotInitializedError):
			self.__update_integration_status('foobar', False)
			return
		self.__update_integration_status('foobar', None)
		self.__foobar_thread = LCAMFoobarControllerTaskThread()
		self.__foobar_thread.error.connect(self.__setup_foobar_thread)
		self.__foobar_thread.update.connect(lambda _ : self.__update_integration_status('foobar', True))
		self.__foobar_thread.start()

	def __setup_twitch_thread (self) -> None:
		self.__twitch_thread = LCAMTwitchInitializationTaskThread(project = self.__project)
		self.__twitch_thread.error.connect(lambda _ : LCAPopupMessage.warning(I18n(self).errors.twitch_stream_title_not_set))
		self.__twitch_thread.start()

	def __setup_keyboard_hotkey_signals (self) -> None:
		self.__hotkey_combos = {}
		self.hotkey.pressed.connect(self.__evt_hotkey_pressed)
		Settings().signals().changed.connect(self.__setup_keyboard_hotkeys)

	def __setup_keyboard_hotkeys (self) -> None:
		for hotkey in Settings().tools.multicast.hotkeys.model_fields.keys():
			if hotkey not in self.__hotkey_combos.get(getattr(Settings().tools.multicast.hotkeys, hotkey), ()):
				break
		else:
			return
		logger.info('Registering hotkeys')
		try:
			self.__keyboard_listener.stop()
		except AttributeError:
			pass
		self.__hotkey_combos = {}
		for hotkey in Settings().tools.multicast.hotkeys.model_fields.keys():
			combo = LCAKeySequence(getattr(Settings().tools.multicast.hotkeys, hotkey)).to_keyboard_string()
			if not combo:
				continue
			self.__hotkey_combos[combo] = self.__hotkey_combos.get(combo, ()) + (hotkey,)
		self.__keyboard_listener = pynput.keyboard.GlobalHotKeys({
			combo: ( lambda l_combo = combo : self.hotkey.pressed.emit(','.join(self.__hotkey_combos[l_combo])) )
				for combo in self.__hotkey_combos.keys()
		})
		if Settings().tools.multicast.hotkeys.mute == Settings().tools.multicast.hotkeys.unmute:
			self.__ensure_lock_toggle_matches_mute_status()
		self.__keyboard_listener.start()

	def __ensure_lock_toggle_matches_mute_status (self) -> None:
		if vkcode := {
			'CapsLock':   0x14,
			'NumLock':    0x90,
			'ScrollLock': 0x91,
		}.get(Settings().tools.multicast.hotkeys.mute, None):
			if LCAProjectState().model.muted != bool(ctypes.windll.user32.GetKeyState(vkcode) & 1):
				with QSignalBlocker(self.hotkey):
					# https://stackoverflow.com/a/46200170/13158743
					ctypes.windll.user32.keybd_event(vkcode, 0, 0, 0)
					ctypes.windll.user32.keybd_event(vkcode, 0, 0x0002, 0)

	def __set_docking_behaviors (self) -> None:
		self.setDockNestingEnabled(True)
		self.setCorner(Qt.Corner.TopLeftCorner, Qt.DockWidgetArea.LeftDockWidgetArea)
		self.setCorner(Qt.Corner.BottomLeftCorner, Qt.DockWidgetArea.LeftDockWidgetArea)
		self.setCorner(Qt.Corner.TopRightCorner, Qt.DockWidgetArea.RightDockWidgetArea)
		self.setCorner(Qt.Corner.BottomRightCorner, Qt.DockWidgetArea.RightDockWidgetArea)

	def _setup_layout (self) -> None:
		if wrapper_widget := QWidget():
			wrapper_layout = QHBoxLayout(wrapper_widget)
			wrapper_layout.setContentsMargins(*([wrapper_layout.spacing() * 2] * 3 + [0]))
			if widget := QFrame():
				widget.setProperty('css_class', 'accent_bordered')
				layout = QVBoxLayout(widget)
				if id_label := LCALabel(
					'<html><h3 style="text-align: center;">'
					+ f'{Settings().series_from_id(self.__project.series_id).name} #{self.__project.entry_number}'
					+ '</h3></html>'
				):
					self.__id_label = id_label
					LCAProjectState().updated_model.connect(self.__update_id_label)
				layout.addWidget(id_label)
				if segment_cbo := LCAComboBox():
					self.__segment_cbo = segment_cbo
					self.__rebuild_segment_cbo()
					segment_cbo.currentDataChanged.connect(self.__evt_segment_changed)
				layout.addWidget(segment_cbo, 1)
				if controls_widget := QWidget():
					controls_widget.setStyleSheet(self.__BUTTONS_STYLESHEET)
					controls_layout = QVBoxLayout(controls_widget)
					controls_layout.setContentsMargins(0, 0, 0, 0)
					if startstop_btn := QPushButton(I18n(self).buttons.start):
						self.__startstop_btn = startstop_btn
						startstop_btn.setStyleSheet('padding: 0.75em;')
						startstop_btn.setEnabled(False)
						startstop_btn.setCheckable(True)
						startstop_btn.setChecked(False)
						startstop_btn.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
						startstop_btn.clicked.connect(self.__evt_startstop_clicked)
					controls_layout.addWidget(startstop_btn)
					if addlbtns_widget := QWidget():
						addlbtns_layout = QHBoxLayout(addlbtns_widget)
						addlbtns_layout.setContentsMargins(0, 0, 0, 0)
						if muteunmute_btn := QPushButton(
							I18n(self).buttons.is_muted
							if LCAProjectState().model.muted
							else I18n(self).buttons.is_unmuted
						):
							self.__muteunmute_btn = muteunmute_btn
							muteunmute_btn.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
							muteunmute_btn.setCheckable(True)
							muteunmute_btn.setChecked(LCAProjectState().model.muted)
							muteunmute_btn.clicked.connect(self.__evt_muteunmute_clicked)
						addlbtns_layout.addWidget(muteunmute_btn)
						if mistake_btn := QPushButton(f'\u26A0\ufe0f {LCAProjectState().model.mistake_count}'):
							self.__mistake_btn = mistake_btn
							mistake_btn.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
							mistake_btn.clicked.connect(self.__evt_mistake_clicked)
						addlbtns_layout.addWidget(mistake_btn)
					controls_layout.addWidget(addlbtns_widget)
				layout.addWidget(controls_widget, 1)
			wrapper_layout.addWidget(widget)
		self.setCentralWidget(wrapper_widget)
		self.__setup_status_bar()
		self.__obs_thread.start()
		self.setEnabled(True)

	def __update_id_label (self, state: LCAProjectStateModel) -> None:
		text  = f'<html><h3 style="text-align: center;">'
		text += f'{Settings().series_from_id(state.project.series_id).name} #{state.project.entry_number}'
		if state.segment_id:
			text += ' &nbsp;&mdash;&nbsp; '
			text += Settings().series_segment_from_id(state.project.series_id, state.segment_id).name
			if state.segment_number:
				text += f' #{state.segment_number}'
		text += '</h3></html>'
		self.__id_label.setText(text)

	def __rebuild_segment_cbo (self) -> None:
		with QSignalBlocker(self.__segment_cbo):
			self.__segment_cbo.clear()
			self.__segment_cbo.setPlaceholderText(I18n(self).segment.select_placeholder)
			for segment in Settings().series_from_id(self.__project.series_id).segments:
				i = 1 if segment.repeatable else 0
				while True:
					slug = LCAProjectFileModel.slug(segment.id, i)
					if slug not in self.__project.events.segments.keys() or not self.__project.events.segments[slug].start_ts:
						break
					if i == 0:
						i = -1
						break
					i += 1
				if i >= 0:
					self.__segment_cbo.addItem(segment.name + (f' #{i}' if i else ''), (segment.id, i))

	def __setup_status_bar (self) -> None:
		self.statusBar().setSizeGripEnabled(False)
		self.__status_lbls = {}
		for integration in ('foobar', 'obs', 'mtgosdk'):
			if logo_lbl := QLabel():
				logo_lbl.setPixmap(Assets.QIcon(f'external/icons/{integration}.png').pixmap(QSize(24, 24)))
			self.statusBar().addPermanentWidget(logo_lbl)
			if status_lbl := QLabel():
				self.__status_lbls[integration] = status_lbl
				status_lbl.setPixmap(Assets.QIcon('icons/help.png').pixmap(QSize(24, 24)))
			self.statusBar().addPermanentWidget(status_lbl)
			self.statusBar().addPermanentWidget(LCASeparator.vertical())
		if plugins_btn := QPushButton(I18n(self).plugins.button):
			plugins_btn.setStyleSheet('margin-right: 0.7em; margin-bottom: 0.4em; margin-top: 0.4em; margin-left: 0.1em;')
			plugins_btn.clicked.connect(lambda : QMenu.exec(self.__build_plugins_menu(), QCursor.pos()))
		self.statusBar().addPermanentWidget(plugins_btn)

	def __build_plugins_menu (self) -> list[QAction]:
		actions = []
		for import_path, plugin_name in LCAPluginManager.list_plugins():
			action = QAction(plugin_name)
			action.triggered.connect(lambda _, l_import_path = import_path : self.__evt_toggle_plugin_activated(l_import_path))
			action.setCheckable(True)
			action.setChecked(LCAPluginManager.is_plugin_loaded(import_path))
			actions.append(action)
		return actions

	def closeEvent (self, event: QCloseEvent) -> None:
		with LCAProjectState() as state:
			state.set_behaviors(
				obs_recording = False,
				writing_to_disk = False,
				ws_broadcasting = False,
			)
		self.__obs_thread.quit()
		self.__mtgosdk_thread.requestInterruption()
		self.__foobar_thread.requestInterruption()
		with Settings():
			Settings().tools.multicast.profile[self.__project.series_id] = \
				Settings().ToolsModel.ToolsMulticastModel.ToolsMulticastProfileModel(
					geometry = base64.b64encode(bytes(self.saveGeometry())),
					state = base64.b64encode(bytes(self.saveState())),
					loaded_plugins = LCAPluginManager.list_loaded_plugins(),
				)
		#self.__obs_thread.wait()
		#self.__mtgosdk_thread.wait()
		#self.__foobar_thread.wait()
		event.accept()

	def __evt_segment_changed (self, segment_info: tuple[str, int | None]) -> None:
		segment_id, segment_number = segment_info
		if (LCAProjectState().model.segment_id == segment_id) and (LCAProjectState().model.segment_number == segment_number):
			return
		self.setEnabled(False)
		with LCAProjectState() as state:
			state.set_segment(segment_id, segment_number)

	def __evt_startstop_clicked (self) -> None:
		if not LCAProjectState().model.segment_id and not LCAProjectState().model.behaviors.obs_recording:
			return
		if LCAPopupMessage.info(
			I18n(self).confirm.stop if LCAProjectState().model.behaviors.obs_recording else I18n(self).confirm.start,
			QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
		) != QMessageBox.StandardButton.Ok:
			return
		self.setEnabled(False)
		with LCAProjectState() as state:
			state.set_behaviors( obs_recording = not state.model.behaviors.obs_recording )
			if not state.model.behaviors.obs_recording:
				state.set_segment(None, 0)

	def __update_integration_status (self, integration: str, status: bool | None) -> None:
		if not self.__status_lbls.get(integration, None):
			return
		self.__status_lbls[integration].setPixmap(Assets.QIcon(f'icons/{ {
			None:  'help',
			True:  'ok',
			False: 'close',
		}[status] }.png').pixmap(24, 24))

	@Slot(bool)
	def __slot_obs_connected (self, success: bool) -> None:
		self.setEnabled(success)
		self.__update_integration_status('obs', True if success else None)

	@Slot(str)
	def __slot_obs_on_scene_changed (self, scene_name: str) -> None:
		self.setEnabled(True)
		self.__rebuild_segment_cbo()
		self.__startstop_btn.setChecked(LCAProjectState().model.behaviors.obs_recording)
		self.__startstop_btn.setText(
			I18n(self).buttons.stop
			if LCAProjectState().model.behaviors.obs_recording
			else I18n(self).buttons.start
		)
		self.__startstop_btn.setEnabled(True)

	@Slot(bool)
	def __slot_obs_on_active_toggled (self, active: bool) -> None:
		self.setEnabled(True)
		self.__rebuild_segment_cbo()
		self.__startstop_btn.setChecked(LCAProjectState().model.behaviors.obs_recording)
		self.__startstop_btn.setText(
			I18n(self).buttons.stop
			if LCAProjectState().model.behaviors.obs_recording
			else I18n(self).buttons.start
		)

	def __evt_mistake_clicked (self) -> None:
		logger.info('Marking a mistake')
		with LCAProjectState() as state:
			state.mark_mistake()
		self.__mistake_btn.setText(f'\u26A0\ufe0f {LCAProjectState().model.mistake_count}')

	def __do_mute (self) -> None:
		logger.info('Do Mute')
		with LCAProjectState() as state:
			state.muted = True
		self.__muteunmute_btn.setChecked(True)
		self.__muteunmute_btn.setText(I18n(self).buttons.is_muted)

	def __do_unmute (self) -> None:
		logger.info('Do Unmute')
		with LCAProjectState() as state:
			state.muted = False
		self.__muteunmute_btn.setChecked(False)
		self.__muteunmute_btn.setText(I18n(self).buttons.is_unmuted)

	def __evt_muteunmute_clicked (self) -> None:
		self.__do_unmute() if LCAProjectState().muted else self.__do_mute()
		self.__ensure_lock_toggle_matches_mute_status()

	def __evt_clip_clicked (self) -> None:
		logger.info('Clip')

	@Slot(str)
	def __evt_hotkey_pressed (self, hotkeys: str) -> None:
		logger.debug(f'Pressed hotkeys: {hotkeys}')
		muted = LCAProjectState().model.muted
		if not self.isEnabled():
			return
		if hotkeys == 'mute,unmute':
			return self.__evt_muteunmute_clicked()
		for hotkey in hotkeys.split(','):
			if ((hotkey == 'muted') and muted) or ((hotkey == 'unmuted') and not muted):
				continue
			getattr(self, f'__evt_{hotkey}_clicked')()

	def __evt_toggle_plugin_activated (self, import_path: str) -> None:
		if LCAPluginManager.is_plugin_loaded(import_path):
			self.findChild(LCAPluginWidget, f'plugin.{import_path}').close()
		else:
			self.__load_and_dock_plugin(import_path)

	def __load_and_dock_plugin (self, import_path: str) -> None:
		dock = LCAPluginManager.load_plugin(self, import_path)
		if not dock:
			LCAPopupMessage.warning(I18n(self).errors.plugin_not_loaded)
			return
		self.addDockWidget(Qt.BottomDockWidgetArea, dock)
		dock.setFloating(True)

	def obs (self) -> LCAMObsRecordPuppeteerWorkerObject:
		return self.__obs_thread.worker

	def setEnabled (self, enabled: bool) -> None:
		super().setEnabled(enabled)

