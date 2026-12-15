package com.example.counseling

import org.junit.Assert.assertEquals
import org.junit.Test

class AppRoleTest {
    @Test
    fun guardianGetsAlertsAndSharedIot() {
        val screens = screensFor(AppRole.Guardian, developerMode = false)
        assertEquals(listOf(AppScreen.Guardian, AppScreen.Iot), screens)
    }

    @Test
    fun userOnlyGetsCounselingGalleryAndPhenotype() {
        val screens = screensFor(AppRole.User, developerMode = false)
        assertEquals(listOf(AppScreen.Chat, AppScreen.Gallery, AppScreen.Phenotype), screens)
    }

    @Test
    fun developerScreensDoNotDependOnSelectedRole() {
        assertEquals(
            screensFor(AppRole.User, developerMode = true),
            screensFor(AppRole.Guardian, developerMode = true),
        )
    }
}
