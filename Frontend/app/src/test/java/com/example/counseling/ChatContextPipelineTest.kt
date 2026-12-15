package com.example.counseling

import com.example.counseling.llm.ChatMessage
import com.example.counseling.llm.ChatRole
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ChatContextPipelineTest {
    @Test
    fun phenotypeAndGalleryContextReachTheLatestUserMessage() {
        val messages = listOf(
            ChatMessage(ChatRole.Assistant, "안녕하세요"),
            ChatMessage(ChatRole.User, "오늘 기분을 이야기하고 싶어요"),
        )

        val result = messages
            .withPhenotypeContext("최근 생활 패턴 요약")
            .withGalleryAnalysisContext("최근 갤러리 활동 요약")

        assertEquals(messages.first(), result.first())
        assertTrue(result.last().content.contains("최근 생활 패턴 요약"))
        assertTrue(result.last().content.contains("최근 갤러리 활동 요약"))
        assertTrue(result.last().content.contains("오늘 기분을 이야기하고 싶어요"))
    }
}
