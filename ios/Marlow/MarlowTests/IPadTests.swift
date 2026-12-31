import Foundation
import SwiftUI
import Testing
import UIKit
@testable import Marlow

/// The iPad basics (docs/tasks/ipad.md).
@MainActor
struct IPadTests {

    // MARK: - The build

    /// Read from the BUILT bundles: an app marked for iPad whose extension is
    /// not is a target missed in project.yml.
    @Test func theAppAndItsExtensionsAreBuiltForIPad() throws {
        let plugIns = try #require(Bundle.main.builtInPlugInsURL)
        let appexes = try FileManager.default.contentsOfDirectory(at: plugIns, includingPropertiesForKeys: nil)
            .filter { ["MarlowShare.appex", "MarlowNotificationService.appex"].contains($0.lastPathComponent) }
        #expect(appexes.count == 2)
        for bundle in [Bundle.main] + appexes.compactMap(Bundle.init(url:)) {
            let families = bundle.infoDictionary?["UIDeviceFamily"] as? [Int]
            #expect(families == [1, 2], "\(bundle.bundleURL.lastPathComponent)")
        }
    }

    // MARK: - The column

    @Test func aWideScreenGetsACappedCentredColumn() async throws {
        let frame = try await columnFrame(in: CGSize(width: 1180, height: 820))
        #expect(frame.width == 720)
        #expect(frame.midX == 590)
    }

    @Test func aPhoneKeepsItsFullWidth() async throws {
        let frame = try await columnFrame(in: CGSize(width: 393, height: 852))
        #expect(frame.width == 393)
    }

    private func columnFrame(in size: CGSize) async throws -> CGRect {
        var measured: CGRect?
        let probe = Color.clear
            .onGeometryChange(for: CGRect.self) { $0.frame(in: .global) } action: { measured = $0 }
            .readableColumn()
            .ignoresSafeArea()
        let window = UIWindow(frame: CGRect(origin: .zero, size: size))
        window.rootViewController = UIHostingController(rootView: probe)
        window.isHidden = false
        window.layoutIfNeeded()
        for _ in 0..<50 where measured == nil { try await Task.sleep(for: .milliseconds(20)) }
        return try #require(measured)
    }

    // MARK: - The on-screen keyboard

    @Test func theKeyboardPushesTheLastMessageUp() {
        #expect(KeyboardRules.keepsLastMessageInView(oldHeight: 1000, newHeight: 640, isFarFromBottom: false))
    }

    @Test func theKeyboardLeavesSomeoneReadingOlderMessagesAlone() {
        #expect(!KeyboardRules.keepsLastMessageInView(oldHeight: 1000, newHeight: 640, isFarFromBottom: true))
    }

    /// The keyboard leaving gives room back; the first measurement (from 0) is
    /// launch, where the initial anchor has already placed the transcript.
    @Test func growingOrFirstMeasuringNeverScrolls() {
        #expect(!KeyboardRules.keepsLastMessageInView(oldHeight: 640, newHeight: 1000, isFarFromBottom: false))
        #expect(!KeyboardRules.keepsLastMessageInView(oldHeight: 0, newHeight: 640, isFarFromBottom: false))
    }

    /// The field keeps its focus while dictating, so Return can arrive then.
    /// It must send what was said, not the draft without it.
    @Test func returnWhileDictatingFinishesAndSends() {
        #expect(KeyboardRules.submit(isRecording: true, canSend: true) == .finishDictation)
        #expect(KeyboardRules.submit(isRecording: false, canSend: true) == .sendDraft)
        #expect(KeyboardRules.submit(isRecording: false, canSend: false) == .nothing)
    }

    // MARK: - Panel shortcuts

    @Test func panelShortcutsWorkFromThePlainChat() {
        #expect(PanelOpener.isEnabled(approvalPending: false, voiceMode: false, whatsNew: false))
    }

    /// Each of these covers the header's buttons, so a tap could not open a
    /// panel; a key must not either. The approval most of all: nothing may
    /// open while a request is waiting.
    @Test func panelShortcutsAreOffUnderWhateverCoversTheHeader() {
        #expect(!PanelOpener.isEnabled(approvalPending: true, voiceMode: false, whatsNew: false))
        #expect(!PanelOpener.isEnabled(approvalPending: false, voiceMode: true, whatsNew: false))
        #expect(!PanelOpener.isEnabled(approvalPending: false, voiceMode: false, whatsNew: true))
    }
}
