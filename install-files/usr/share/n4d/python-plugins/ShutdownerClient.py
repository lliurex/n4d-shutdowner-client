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

	NATFREE_STARTUP = True

	def __init__(self):
		
		self.core = n4dcore.Core.get_core()
		self.cron_file = Path("/etc/cron.d/lliurex-shutdowner")
		self.adi_cron_file = Path("/etc/cron.d/lliurex-shutdowner-adi")
		self.adi_cron_custom_file = Path("/etc/cron.d/lliurex-shutdowner-adi-custom")
		self.desktop_cron_file = Path("/etc/cron.d/lliurex-shutdowner-desktop")
		self.override_shutdown_folder = Path("/etc/lliurex-shutdowner")
		self.override_shutdown_token = self.override_shutdown_folder/"client-override_shutdown.token"
		self._check_thread = None
		self._startup_lock = threading.Lock()
		self._last_timestamp = 0.0	
		
	#def init

	def startup(self,options):
		
		if self._is_adi_client():
			self._clean_environtment()
			self._startup()
		
	#def startup

	def _clean_environtment(self):

		try:
			ret = self.core.delete_variable("SHUTDOWNER")
		except Exception as e:
			pass
			
		self.desktop_cron_file.unlink(missing_ok=True)
		self.adi_cron_file.unlink(missing_ok=True)
		self.adi_cron_custom_file.unlink(missing_ok=True)


	#def _clean_environtment
	'''
	def _check_connection(self):
		
		remove_cron = True
		max_retry = 10
		time_to_check = 1
		time_count = 0
		count_retry = 1
		time.sleep(2)

		while True:
			if time_count >= time_to_check:
				remove_cron = self._check_connection_with_adi()
				if remove_cron:
					break
				else:
					if count_retry < max_retry:
						count_retry += 1
						time_count = 0
					else:
						break
			else:
				time_count += 1

			time.sleep(1)

		if remove_cron:
			self.desktop_cron_file.unlink(missing_ok=True)


		self._startup()
	
	'''
	def _startup(self):
		
		self.core.register_variable_trigger("SHUTDOWNER","ShutdownerClient",self.shutdowner_trigger)
		
		tries = 10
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
						override_shutdown = True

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
			if value.get("cron_enabled"):
				if value.get("cron_content") is not None:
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
	
	def _is_adi_client(self):

		try:
			result = subprocess.run(
				['lliurex-version', '-v'],
				stdout=subprocess.PIPE,
				stderr=subprocess.PIPE,
				text=True,
				check=True
			)

			flavours = [x.strip() for x in result.stdout.split(',') if x.strip()]
			is_adi = any('adi' in item or 'pro' in item for item in flavours)
			
			if not is_adi:
				return any('alu' in item for item in flavours)
			else:
				return False

		except (subprocess.CalledProcessError, FileNotFoundError) as e:
			print(f"[ShutdownerClient]: Error checking LliureX version: {e}")
			return False
	
	#def _is_adi_client
	
	def _check_connection_with_adi(self):

		try:
			client=n4d.client.Client('https://server:9779',timeout=10)
			test=client.ShutdownerManager.is_cron_enabled()
			return True
		except Exception as e:
			return False

	#def _check_connection_with_adi

#class ShutdownerClient

