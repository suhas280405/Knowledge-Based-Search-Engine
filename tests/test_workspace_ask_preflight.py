"""A selected/stale file picker must not be presented as an indexed workspace."""
import unittest
from unittest.mock import patch
from ragchallenge.gui import enhanced_main as gui


class AskPreflightTests(unittest.TestCase):
    def test_empty_refreshed_or_failed_workspace_never_calls_generation(self):
        for documents in ([], [dict(status='failed',chunks=0)], [dict(status='ready',chunks=0)]):
            with patch.object(gui,'list_user_documents',return_value={'documents':documents}), patch.object(gui,'ask_question') as ask:
                result=gui.ui_ask('What are the certifications?', 'personal','Groq')
                self.assertIn('Add documents first',result[0])
                self.assertIn('Selecting a file only stages it',result[0])
                self.assertNotIn('not enough information',result[0])
                ask.assert_not_called()

    def test_ready_document_reaches_selected_provider_and_question(self):
        with patch.object(gui,'list_user_documents',return_value={'documents':[dict(status='ready',chunks=4)]}), \
             patch.object(gui,'ask_question',return_value=('answer','','sources','')) as ask:
            self.assertEqual(gui.ui_ask('Certifications?', 'personal','Groq')[0],'answer')
            ask.assert_called_once_with('Certifications?','personal',provider='Groq')

    def test_unavailable_catalog_is_not_reported_as_absent_evidence(self):
        with patch.object(gui,'list_user_documents',return_value={'error':'Service unavailable'}), patch.object(gui,'ask_question') as ask:
            self.assertIn('Could not check your documents',gui.ui_ask('Question','personal','Gemini')[0])
            ask.assert_not_called()

    def test_builtin_and_combined_modes_keep_existing_collection_semantics(self):
        for mode in ('default','combined'):
            with patch.object(gui,'list_user_documents') as listing, patch.object(gui,'ask_question',return_value=('answer','','','')) as ask:
                gui.ui_ask('Question',mode,'Gemini')
                listing.assert_not_called()
                ask.assert_called_once_with('Question',mode,provider='Gemini')
