import SwiftUI
import UIKit

/// UITextView gives the format toolbar a UTF-16 cursor and selection on iOS 17.
struct BodyEditor: UIViewRepresentable {
    @Binding var text: String
    @Binding var selection: NSRange
    @Binding var editing: Bool
    let focus: Bool

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    func makeUIView(context: Context) -> UITextView {
        let view = UITextView()
        view.delegate = context.coordinator
        view.backgroundColor = nil
        view.font = .preferredFont(forTextStyle: .body)
        view.adjustsFontForContentSizeCategory = true
        view.textColor = Solarized.appText
        view.accessibilityLabel = "Note body"
        view.text = text
        view.selectedRange = NSRange(location: text.utf16.count, length: 0)
        if focus { DispatchQueue.main.async { view.becomeFirstResponder() } }
        return view
    }

    func updateUIView(_ view: UITextView, context: Context) {
        context.coordinator.parent = self
        guard view.markedTextRange == nil else { return }
        if view.text != text {
            view.text = text
            if NSMaxRange(selection) <= text.utf16.count { view.selectedRange = selection }
        }
    }

    final class Coordinator: NSObject, UITextViewDelegate {
        var parent: BodyEditor
        init(_ parent: BodyEditor) { self.parent = parent }

        func textViewDidBeginEditing(_ view: UITextView) { parent.editing = true }
        func textViewDidEndEditing(_ view: UITextView) { parent.editing = false }

        func textViewDidChange(_ view: UITextView) {
            parent.selection = view.selectedRange
            parent.text = view.text
        }

        func textViewDidChangeSelection(_ view: UITextView) {
            if view.isFirstResponder { parent.selection = view.selectedRange }
        }

        func textView(_ view: UITextView, shouldChangeTextIn range: NSRange, replacementText text: String) -> Bool {
            guard text == "\n", range.length == 0 else { return true }
            let source = view.text as NSString
            let start = source.lineRange(for: range).location
            let prefix = NSRange(location: start, length: range.location - start)
            guard let parts = Markdown.groups(Markdown.row, source.substring(with: prefix)) else { return true }
            if parts[3].isEmpty {
                view.text = source.replacingCharacters(in: prefix, with: "")
                view.selectedRange = NSRange(location: start, length: 0)
            } else {
                let marker = parts[2].replacingOccurrences(of: #"\[[xX]\]"#, with: "[ ]", options: .regularExpression)
                let insert = "\n" + parts[1] + marker
                view.text = source.replacingCharacters(in: range, with: insert)
                view.selectedRange = NSRange(location: range.location + insert.utf16.count, length: 0)
            }
            textViewDidChange(view)
            return false
        }
    }
}
