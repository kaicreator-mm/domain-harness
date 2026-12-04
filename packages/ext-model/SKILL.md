# Ext Model
- @kaicreator/dh-ext-model, Node >=22.12, static root.
- CliDecisionAdapter(command:NativeDecisionCommand) implements TypedDecisionAdapter.
- 用 TypedDecisionElement.decide 在受控 Workflow 内执行；业务验证、模型身份及采用资格由宿主负责。
- 仅可信命令，无 shell 执行用户输入；取消和远端结算边界见 README.md。

- CliKnnRegressor(python,version,timeoutMs?)：predict(input,signal?) -> bounded numeric predictions; actual sklearn optional external runtime, no SDK or npm dependency. Business validates measurements and consumes predictions only under its own policy.
