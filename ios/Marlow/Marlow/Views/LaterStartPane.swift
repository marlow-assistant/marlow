import SwiftUI

/// Settings > Your day > Weekends and holidays (docs/tasks/later-start.md).
/// Its own pane so the optional-holidays hint and link have room.
struct LaterStartPane: View {
    @ObservedObject var model: YourDayModel
    let deviceToken: String?

    var body: some View {
        Form {
            if let times = model.times, let lateStart = times.lateStart {
                let on = lateStart != LaterStart.off
                Section {
                    Toggle("Start later", isOn: Binding(
                        get: { on },
                        set: { send(.start($0 ? LaterStart.defaultTime : LaterStart.off)) }
                    ))
                    if on {
                        LabeledContent("Not before") {
                            QuarterHourPicker(date: Binding(
                                get: { YourDay.date(from: lateStart) ?? Date() },
                                set: { send(.start(YourDay.string(from: $0))) }
                            ))
                        }
                    }
                } footer: {
                    VStack(alignment: .leading, spacing: 4) {
                        Text(LaterStart.footer)
                        if let message = model.message {
                            Text(message).foregroundStyle(.red)
                        }
                    }
                }
                if on {
                    if let countries = model.countries {
                        holidays(times, countries)
                    } else if model.countriesFailed {
                        Section {} footer: { Text(LaterStart.loadFailed) }
                    }
                }
            }
        }
        .navigationTitle("Weekends and holidays")
        .navigationBarTitleDisplayMode(.inline)
        .task {
            guard let deviceToken else { return }
            await model.loadHolidays(api: APIClient(), deviceToken: deviceToken)
        }
    }

    private func holidays(_ times: YourDayModel.Times, _ countries: [LaterStart.Country]) -> some View {
        let region = times.holidayRegion ?? LaterStart.noRegion
        let hint = LaterStart.hint(countries, region: region)
        return Section {
            NavigationLink {
                RegionList(countries: countries, region: region) { send(.region($0)) }
            } label: {
                LabeledContent("Holidays", value: name(of: region, in: countries))
            }
            if hint.hasOptional {
                Toggle("Include optional holidays", isOn: Binding(
                    get: { times.optionalHolidays ?? false },
                    set: { send(.optional($0)) }
                ))
            }
        } footer: {
            VStack(alignment: .leading, spacing: 8) {
                Text(hint.text)
                if let label = hint.linkLabel, let link = hint.link {
                    Link(label, destination: link).font(.footnote)
                }
            }
        }
    }

    private func name(of region: String, in countries: [LaterStart.Country]) -> String {
        countries.flatMap(\.regions).first { $0.code == region }?.name ?? "None"
    }

    private func send(_ change: LaterStart.Change) {
        guard let deviceToken else { return }
        Task { await model.setLaterStart(change, api: APIClient(), deviceToken: deviceToken) }
    }
}

/// Where the user lives, by country. Not a `Picker`: pushed, it draws a
/// section's title as one more row, so "Canada" looked like a choice
/// (simulator, 2026-12-26).
private struct RegionList: View {
    let countries: [LaterStart.Country]
    let region: String
    let pick: (String) -> Void
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        List {
            Section { row(LaterStart.noRegion, "None") }
            ForEach(countries) { country in
                Section(country.name) {
                    ForEach(country.regions) { row($0.code, $0.name) }
                }
            }
        }
        .navigationTitle("Holidays")
        .navigationBarTitleDisplayMode(.inline)
    }

    private func row(_ code: String, _ name: String) -> some View {
        Button {
            pick(code)
            dismiss()
        } label: {
            HStack {
                Text(name).foregroundStyle(Color.primary)
                Spacer()
                if code == region { Image(systemName: "checkmark").foregroundStyle(.tint) }
            }
            .contentShape(Rectangle())
        }
        .accessibilityAddTraits(code == region ? .isSelected : [])
    }
}
