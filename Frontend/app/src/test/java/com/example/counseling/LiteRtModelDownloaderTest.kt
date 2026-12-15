package com.example.counseling

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class LiteRtModelDownloaderTest {
    @Test
    fun progressHandlesUnknownAndBounds() {
        assertNull(modelDownloadPercent(10L, -1L))
        assertEquals(25, modelDownloadPercent(250L, 1_000L))
        assertEquals(100, modelDownloadPercent(2_000L, 1_000L))
    }

    @Test
    fun storedModelOptionFallsBackToE2B() {
        assertEquals(LiteRtModelOption.E4B, LiteRtModelOption.fromStoredName("E4B"))
        assertEquals(LiteRtModelOption.E2B, LiteRtModelOption.fromStoredName(null))
        assertEquals(LiteRtModelOption.E2B, LiteRtModelOption.fromStoredName("unknown"))
    }
}
