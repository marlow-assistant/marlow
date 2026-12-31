import SwiftUI

/// Settings > Garmin: whether the box has a working key, when it last
/// checked, and the one way out. Key entry stays on the box
/// (docs/tasks/garmin-sync.md), so this pane never takes a key.
struct GarminPane: View {
    @ObservedObject var model: GarminModel
    let deviceToken: String?
    @State private var confirming = false
    @Environment(\.panelDock) private var dock

    var body: some View {
        Form {
            if let status = model.status {
                let summary = GarminFormat.summary(status)
                Section {
                    Text(summary.headline).font(.headline)
                    if let detail = summary.detail {
                        HStack(spacing: 8) {
                            if summary.busy { ProgressView().accessibilityLabel("Syncing") }
                            Text(detail).font(.subheadline).foregroundStyle(.secondary)
                        }
                    }
                }
                if !summary.rows.isEmpty {
                    Section {
                        ForEach(summary.rows, id: \.title) { row in
                            LabeledContent(row.title, value: row.value)
                        }
                    } footer: {
                        Text(GarminFormat.retentionNote)
                    }
                }
                if summary.canTurnOff {
                    Section {
                        Button(GarminFormat.turnOffButton, role: .destructive) {
                            confirming = true
                        }
                        .disabled(model.isTurningOff || deviceToken == nil)
                    } footer: {
                        if model.turnOffFailed {
                            Text(GarminFormat.turnOffFailed)
                        }
                    }
                }
            } else if model.loadFailed {
                Section {
                    Text(GarminFormat.loadFailed).foregroundStyle(.secondary)
                }
            }
        }
        .navigationTitle("Garmin")
        .navigationBarTitleDisplayMode(.inline)
        .task {
            guard let deviceToken else { return }
            await model.refresh(api: APIClient(), deviceToken: deviceToken)
            // While a backfill runs, look again so the line moves and goes
            // when it's done (Mike, 2026-12-20: "it looks very static").
            await model.follow(api: APIClient(), deviceToken: deviceToken)
        }
        .confirmationDialog(
            GarminFormat.confirmTitle,
            isPresented: $confirming,
            titleVisibility: .visible
        ) {
            Button(GarminFormat.confirmAction, role: .destructive) {
                guard let deviceToken else { return }
                Task { await model.turnOff(api: APIClient(), deviceToken: deviceToken) }
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text(GarminFormat.confirmMessage)
        }
        .onChange(of: dock?.isCovered) { _, covered in
            if covered == true { confirming = false }
        }
    }
}
