import io
import json
import queue
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch, call

from gemini_chat import (ChatSession, read_input, run_chat_loop,
                         HISTORY_EXCHANGE_LIMIT, SUMMARY_MAX_CHARACTERS)


class ChatTests(unittest.TestCase):
    def setUp(self):
        self.output = patch("sys.stdout", new_callable=io.StringIO)
        self.captured = self.output.start()
        self.addCleanup(self.output.stop)
        self.pet = Mock()
        self.pet.context.return_value = "Mood: curious; Energy: 60"
        self.client = Mock()
        self.client.models.generate_content_stream.side_effect = lambda **kwargs: iter([
            SimpleNamespace(text="Hi!")
        ])
        self.client.models.generate_content.return_value = SimpleNamespace(text="User is studying chemistry.")
        self.session = ChatSession(self.client, "test-model", self.pet)

    def request(self):
        return self.client.models.generate_content_stream.call_args.kwargs

    def fill(self, count):
        for i in range(count):
            self.assertTrue(self.session.reply(f"message {i}"))

    def test_user_interaction_precedes_context(self):
        calls = []
        self.pet.interact.side_effect = lambda action: calls.append(action)
        self.pet.context.side_effect = lambda: calls.append("context") or "Mood: curious"
        self.assertTrue(self.session.reply("hello"))
        self.assertEqual(calls, ["chat", "context"])
        self.assertEqual(self.request()["contents"][-1].parts[0].text, "hello")
        self.assertIn("Mood: curious", self.request()["config"].system_instruction)

    def test_history_is_plain_and_only_current_state_is_sent(self):
        self.session.reply("hello")
        self.pet.context.return_value = "Mood: sleepy; Energy: 20"
        self.session.reply("how are you?")
        request = self.request()
        self.assertEqual([m.parts[0].text for m in request["contents"]], ["hello", "Hi!", "how are you?"])
        self.assertNotIn("Mood: curious", request["config"].system_instruction)
        self.assertEqual(request["config"].system_instruction.count("Mood: sleepy"), 1)
        self.assertEqual(len(self.session.history), 4)

    def test_failure_preserves_history_and_interaction(self):
        self.session.reply("first")
        before = self.session.history
        self.session.summary = "Existing memory"
        self.client.models.generate_content_stream.side_effect = OSError("offline")
        self.assertFalse(self.session.reply("hello"))
        self.assertEqual(self.pet.interact.call_count, 2)
        self.assertEqual(self.session.history, before)
        self.assertEqual(self.session.summary, "Existing memory")
        self.client.models.generate_content.assert_not_called()

    def test_partial_stream_failure_does_not_commit(self):
        def broken(**kwargs):
            yield SimpleNamespace(text="Partial reply")
            raise OSError("connection lost")
        self.client.models.generate_content_stream.side_effect = broken
        self.assertFalse(self.session.reply("hello"))
        self.assertEqual(self.session.history, [])

    def test_initial_checkin_has_no_fake_user_turn_or_social_boost(self):
        self.assertTrue(self.session.reply())
        self.pet.interact.assert_not_called()
        request = self.request()
        self.assertEqual(request["contents"][-1].role, "user")
        self.assertIn("Application event", request["contents"][-1].parts[0].text)
        self.assertEqual(len(self.session.history), 1)
        self.assertEqual(self.session.history[0].role, "model")
        self.assertEqual(self.session.exchanges, [])

    def test_checkin_attaches_to_latest_exchange_with_valid_request(self):
        self.fill(20)
        before = self.session.history
        self.pet.interact.reset_mock()
        self.assertTrue(self.session.reply())
        request = self.request()
        self.assertEqual(request["contents"][:-1], before)
        self.assertEqual(request["contents"][-1].role, "user")
        self.assertEqual(len(self.session.exchanges), 20)
        self.assertEqual(len(self.session.exchanges[-1]), 3)
        self.assertTrue(all("Application event" not in m.parts[0].text for m in self.session.history))
        self.client.models.generate_content.assert_not_called()
        self.pet.interact.assert_not_called()

    def test_failed_checkin_preserves_history_without_social_change(self):
        self.session.reply("hello")
        before = self.session.history
        self.pet.interact.reset_mock()
        self.client.models.generate_content_stream.side_effect = OSError("offline")
        self.assertFalse(self.session.reply())
        self.pet.interact.assert_not_called()
        self.assertEqual(self.session.history, before)

    def test_empty_reply_preserves_history(self):
        self.client.models.generate_content_stream.side_effect = lambda **kwargs: iter([])
        self.assertFalse(self.session.reply("hello"))
        self.assertEqual(self.session.history, [])

    def test_twenty_one_exchanges_summarizes_oldest_and_keeps_twenty(self):
        self.fill(20)
        self.client.models.generate_content.assert_not_called()
        self.session.reply("message 20")
        self.assertEqual(len(self.session.exchanges), HISTORY_EXCHANGE_LIMIT)
        self.assertEqual(len(self.session.history), 40)
        self.assertEqual(self.session.history[0].parts[0].text, "message 1")
        self.assertEqual(self.session.history[-2].parts[0].text, "message 20")
        payload = json.loads(self.client.models.generate_content.call_args.kwargs["contents"])
        self.assertEqual([m["text"] for m in payload["older_messages"]], ["message 0", "Hi!"])
        self.assertEqual(self.session.summary, "User is studying chemistry.")
        # The 21st request contains the prior 20 exchanges plus its pending message.
        self.assertEqual(len(self.request()["contents"]), 41)

    def test_repeated_compaction_replaces_and_caps_summary(self):
        self.fill(21)
        previous = self.session.summary
        self.client.models.generate_content.return_value = SimpleNamespace(text="x" * 2500)
        self.session.reply("message 21")
        payload = json.loads(self.client.models.generate_content.call_args.kwargs["contents"])
        self.assertEqual(payload["previous_summary"], previous)
        self.assertEqual(payload["older_messages"][0]["text"], "message 1")
        self.assertEqual(self.session.summary, "x" * SUMMARY_MAX_CHARACTERS)
        self.assertIn(previous, self.request()["config"].system_instruction)
        self.assertEqual(len(self.session.history), 40)

    def test_summary_failures_keep_previous_summary_and_trim(self):
        for result in (OSError("offline"), SimpleNamespace(text="")):
            with self.subTest(result=result):
                self.session.reset()
                self.fill(20)
                self.session.summary = "Previous summary"
                if isinstance(result, Exception):
                    self.client.models.generate_content.side_effect = result
                else:
                    self.client.models.generate_content.side_effect = None
                    self.client.models.generate_content.return_value = result
                self.assertTrue(self.session.reply("overflow"))
                self.assertEqual(len(self.session.exchanges), 20)
                self.assertEqual(self.session.summary, "Previous summary")
                self.assertIn("Older details could not be preserved", self.captured.getvalue())

    def test_initial_idle_reply_and_attached_idle_are_summarized(self):
        self.session.reply()
        self.session.reply("first")
        self.session.reply()
        self.fill(20)
        payload = json.loads(self.client.models.generate_content.call_args.kwargs["contents"])
        self.assertEqual([m["role"] for m in payload["older_messages"]], ["model", "user", "model", "model"])
        self.assertEqual(self.session.initial_messages, [])
        self.assertEqual(len(self.session.exchanges), 20)

    def test_reset_clears_all_memory_and_preserves_pet(self):
        self.session.reply()
        self.session.reply("hello")
        self.session.summary = "Previous summary"
        self.pet.reset_mock()
        self.session.reset()
        self.assertEqual(self.session.history, [])
        self.assertEqual(self.session.summary, "")
        self.assertEqual(self.session.exchanges, [])
        self.assertEqual(self.pet.mock_calls, [])

    def test_idle_once_and_rearms_on_user_input_even_after_failure(self):
        now = [0]
        events = Mock()
        polls = [0]
        def get(timeout):
            polls[0] += 1
            now[0] = polls[0] * 600
            if polls[0] == 3:
                return ("hello", now[0])
            if polls[0] == 6:
                return (None, now[0])
            raise queue.Empty
        events.get.side_effect = get
        events.get_nowait.side_effect = queue.Empty
        session = Mock()
        session.reply.return_value = False
        run_chat_loop(session, self.pet, events, clock=lambda: now[0])
        self.assertEqual(session.reply.call_args_list, [call(), call("hello"), call()])
        self.pet.save.assert_called()

    def test_input_at_idle_boundary_has_priority(self):
        now = [0]
        events = Mock()
        def get(timeout):
            now[0] = 600
            raise queue.Empty
        events.get.side_effect = get
        events.get_nowait.return_value = ("/exit", 600)
        session = Mock()
        run_chat_loop(session, self.pet, events, clock=lambda: now[0])
        session.reply.assert_not_called()
        self.pet.save.assert_called_once()

    def test_interrupt_saves(self):
        events = Mock()
        events.get.side_effect = KeyboardInterrupt
        run_chat_loop(Mock(), self.pet, events)
        self.pet.save.assert_called_once()

    def test_input_reader_timestamps_and_eof(self):
        events = queue.Queue()
        reader = Mock(side_effect=["hello", "", EOFError()])
        read_input(events, clock=lambda: 123, reader=reader)
        self.assertEqual([events.get_nowait() for _ in range(3)], [("hello", 123), ("", 123), (None, 123)])


if __name__ == "__main__":
    unittest.main()
