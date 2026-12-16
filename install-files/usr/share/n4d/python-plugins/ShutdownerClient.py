#!/usr/bin/python3
import os
import subprocess
import threading
import time
import n4d.server.core as n4dcore
import n4d.responses
import n4d.client
import re
from pathlib import Path

class ShutdownerClient:

	NATFREE_STARTUP=True

	def __init__(self):
		
		self.core=n4dcore.Core.get_core()
		self.cron_file = Path("/etc/cron.d/lliurex-shutdowner")
		self.desktop_cron_file = Path("/etc/cron.d/lliurex-shutdowner-desktop")
		self.thinclient_cron_file = Path("/etc/cron.d/lliurex-shutdowner-thinclients")
		self.override_shutdown_folder = Path("/etc/lliurex-shutdowner")
		self.override_shutdown_token = self.override_shutdown_folder / "client-override_shutdown.token"
		self.adi_cron_file = Path("/etc/cron.d/lliurex-shutdowner-adi")
		self.adi_cron_custom_file = Path("/etc/cron.d/lliurex-shutdowner-adi-custom")
		self._last_timestamp = 0.0	
		self.is_desktop = False
		self.is_adi_client = False
		self._check_thread = None
		self._startup_lock = threading.Lock()

	#def init
	
	def startup(self,options):

		if self._is_client_mode():
			with self._startup_lock:
				if self._check_thread is not None and self._check_thread.is_alive():
					return

				self._check_thread = threading.Thread(target = self._check_connection)
				self._check_thread.daemon = True
				self._check_thread.start()

		elif self.is_adi_client:
			self._clean_environment()
			self._startup()
				
	#def startup

	def _clean_environment(self):

		try:
			ret = self.core.delete_variable("SHUTDOWNER")
		except Exception as e:
			pass
			
		self.desktop_cron_file.unlink(missing_ok=True)
		self.adi_cron_file.unlink(missing_ok=True)
		self.adi_cron_custom_file.unlink(missing_ok=True)
		self.thinclient_cron_file.unlink(missing_ok=True)

	#def _clean_environment
	
	def _check_connection(self):
		
		if self._is_client_mode():
			remove_cron  = True
			if self.is_desktop:
				
				max_retry = 10
				time_to_check = 1
				time_count = 0
				count_retry = 1
				time.sleep(2)

				while True:
					if time_count >= time_to_check:
						remove_cron = self._check_connection_with_server()
						if remove_cron:
							break
						else:
							if count_retry < max_retry:
								count_retry += 1
								time_count  =0
							else:
								break
					else:	
						time_count += 1
					time.sleep(1)

			if remove_cron:
				self.desktop_cron_file.unlink(missing_ok=True)
				self.thinclient_cron_file.unlink(missing_ok=True)
				self.adi_cron_file.unlink(missing_ok=True)
				self.adi_cron_custom_file.unlink(missing_ok=True)
				self._startup()
			else:
				if self.thinclient_cron_file.exists():
					self.thinclient_cron_file.rename(self.desktop_cron_file)
					self.cron_file.unlink(missing_ok=True)
				elif self.cron_file.exists():
					self.cron_file.rename(self.desktop_cron_file)
		
	def _startup(self):
		
		self.core.register_variable_trigger("SHUTDOWNER","ShutdownerClient",self.shutdowner_trigger)
		
		# Making sure we're able to read SHUTDOWNER var from server
		tries=10
		for x in range(0,tries):
			self.shutdowner_var = self.core.get_variable("SHUTDOWNER").get("return")
			if self.shutdowner_var is not None:
				self.shutdowner_trigger(self.shutdowner_var)
				break
			else:
				time.sleep(1)
				
		if self.shutdowner_var is None:
			self.shutdowner_var = {}
			self.shutdowner_var["shutdown_signal"] = 0
			self.cron_file.unlink(missing_ok=True)

	#def startup
	
	def shutdowner_trigger(self,value):
		
		override_shutdown = False
		override_shutdown_enabled = self._is_override_shutdown_enabled()

		if value is not None:
			timestamp = value.get("timestamp")
			if timestamp is None or timestamp != self._last_timestamp:
				if timestamp is not None:
					self._last_timestamp = timestamp

				if not value.get("cron_values").get("server_shutdown"):
					if override_shutdown_enabled:
						override_shutdown=True

				if not override_shutdown:
					if value.get("cron_enabled") and value.get("cron_content") is not None:
						value["cron_content"] = value.get("cron_content").replace("&gt;&gt;",">>")
						self._create_cron_file(value)
					else:
						self._delete_cron_file()

					if value.get("shutdown_signal") > self.shutdowner_var.get("shutdown_signal"):
						self.shutdown()
				else:
					self._delete_cron_file()
		
	#def shutdowner_trigger
	
	def shutdown(self):
		
		subprocess.run(["shutdown","-h","now"])
		
	#def shutdown

	def is_shutdown_override_enabled(self):

		is_enabled = self._is_override_shutdown_enabled()
		
		return n4d.responses.build_successful_call_response(is_enabled)

	#def is_shutdown_override_enabled

	def enable_override_shutdown(self):

		value = self.core.get_variable("SHUTDOWNER").get("return")
		ret = False
		if not value.get("cron_values").get("server_shutdown"):
			self._create_override_shutdown_token()
			self._delete_cron_file()
			ret = True
		
		return n4d.responses.build_successful_call_response(ret)

	#def enable_override_shutdown

	def disable_override_shutdown(self):

		self._delete_override_shutdown_token()
		value = self.core.get_variable("SHUTDOWNER").get("return")

		if value is not None:
			if value.get("cron_enabled") and value.get("cron_content") is not None:
				value["cron_content"] = value.get("cron_content").replace("&gt;&gt;",">>")
				self._create_cron_file(value)

		return n4d.responses.build_successful_call_response()

	#def disable_override_shutdown

	def _is_override_shutdown_enabled(self):

		if not self.override_shutdown_folder.exists():
			return False
	
		if self.override_shutdown_token.exists():
			return True
		
		return False

	#def _is_override_shutdown_enabled 

	def _create_cron_file(self,value):

		self.cron_file.write_text(value.get("cron_content"),encoding="utf-8")

	#def _create_cron_file

	def _delete_cron_file(self):

		self.cron_file.unlink(missing_ok=True)

	#def _delete_cron_file

	def _create_override_shutdown_token(self):

		self.override_shutdown_folder.mkdir(parents=True, exist_ok=True)
		self.override_shutdown_token.touch()

	#def _create_override_shutdown_token

	def _delete_override_shutdown_token(self):

		self.override_shutdown_token.unlink(missing_ok=True)

	#def _delete_override_shutdown_token
	
	def _is_client_mode(self):

		is_client = False
		self.is_desktop = False
		self.is_adi_client = False

		try:
			result = subprocess.run(
				['lliurex-version', '-v'],
				stdout=subprocess.PIPE,
				stderr=subprocess.PIPE,
				text=True,
				check=True
			)

			flavours = [x.strip() for x in result.stdout.split(',') if x.strip()]

			if any('adi' in item or 'pro' in item for item in flavours):
				return is_client

			if any('alu' in item for item in flavours):
				self.is_adi_client = True
				return is_client

			if any('server' in item for item in flavours):
				return is_client

			if any('client' in item for item in flavours):
				is_client = True

			if any('desktop' in item for item in flavours):
				self.is_desktop = True

			return is_client

		except (subprocess.CalledProcessError, FileNotFoundError) as e:
			print(f"[ShutdownerManager]: Error checking LliureX version: {e}")	
			return is_client
			
	#def _is_client_mode

	def _check_connection_with_server(self):

		try:
			client=n4d.client.Client('https://server:9779',timeout=10)
			test=client.ShutdownerManager.is_cron_enabled()
			return True
		except Exception as e:
			return False

	#def _check_connection_with_server

#class ShutdownerClient
