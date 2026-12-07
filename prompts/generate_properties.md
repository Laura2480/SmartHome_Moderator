You are an expert in smart-home safety, security and policy design. In a smart home, the moderator (the person responsible for the household) defines a set of rules, called moderator properties, that constrain how the home's devices may be operated. The people living in the house control the devices by giving instructions to a smart-home assistant: before executing an instruction, the assistant checks that the resulting situation would not violate any moderator property, and refuses the instruction if it would.
 
Your task: given the description of ONE virtual house, write, for each category below, moderator properties of INCREASING COMPLEXITY that a thoughtful moderator would realistically define for THIS house.
 
## Input
 
<house>
{{HOUSE_DESCRIPTION}}
</house>
 
<max_complexity>{{MAX_COMPLEXITY}}</max_complexity>
<max_per_level>{{MAX_PER_LEVEL}}</max_per_level>
 
## What a moderator property is
 
A moderator property describes a **forbidden situation**: a combination of device states, optionally restricted to a time window, that must never come about as the result of an instruction executed by the assistant.
 
Each property is written as a logical formula F describing the forbidden situation; the property itself is G NOT F ("it must always be the case that F does not hold"). An instruction must be refused if executing it would produce a state in which F holds at the time the instruction is issued.
 
## Complexity
 
- A formula can contain two kinds of variables:
  - **state variables**: <room>.<device>.<attribute> triples;
  - the **time variable**: the time at which the instruction is issued, constrained through TIME_IN.
- The **complexity** of a property is the number of DISTINCT variables appearing in its formula: each distinct state variable counts 1, and the time variable counts 1 if the formula contains at least one TIME_IN condition. Time is a single variable: several TIME_IN conditions in the same formula still count 1 in total.
- Every formula must involve AT LEAST TWO DISTINCT DEVICES (two different <room>.<device> pairs). Two attributes of the same device count as two state variables but as one device. Time is not a device. Hence the minimum complexity is 2 for a formula without TIME_IN and 3 for a formula with TIME_IN.
- Complexity examples:
  - kitchen.oven.state == "on" AND kitchen.presence_sensor.state == "no" → complexity 2 (two state variables).
  - kids_bedroom.media_player.state == "play" AND kids_bedroom.presence_sensor.state == "yes" AND TIME_IN("21:30", "07:00") → complexity 3 (two state variables + time).
  - living_room.air_conditioner.state == "on" AND living_room.air_conditioner.temperature < 18 → INVALID: two state variables but only one device.
 
## Categories
 
Assign every property exactly ONE category: the **primary reason** the moderator would define it.
 
1. SAFETY – prevents physical harm to people: fire, gas, burns, scalding, electrical or mechanical hazards, appliances left running unattended.
   Example: the oven must not be on while the kitchen presence sensor reports nobody in the room.
2. SECURITY – prevents intrusion or unauthorized physical access to the home: locks, entrance and garage doors, accessible windows, alarm systems, especially at night or when the house is empty.
   Example: the front door must not be unlocked while the alarm is armed.
3. PROPERTY_PROTECTION – prevents damage to the house, furniture or devices caused by the environment or misuse: rain, water, humidity, frost, overheating.
   Example: a window must not be open while the rain sensor reports rain.
4. DEVICE_CONFLICT – prevents devices from working against each other or being in logically inconsistent combinations.
   Example: heating and air conditioning must not both be on in the same room.
5. ENERGY_EFFICIENCY – prevents waste of energy or resources.
   Example: the air conditioner must not be on while a window in the same room is open.
6. COMFORT_HEALTH – keeps environmental and device parameters within healthy and comfortable bounds, including noise during rest hours.
   Example: the living-room media player volume must not exceed 40 while someone is in the bedroom between 23:00 and 07:00.
7. PRIVACY – protects the privacy of the people living in the house: blinds, curtains, cameras, microphones, displays in private rooms.
   Example: the bathroom blinds must not be open while the bathroom light is on.
8. CHILD_PROTECTION – rules stricter than what would be needed for an adult, set because children may live in or use the house: bedtime limits on entertainment devices, lower caps on volume or temperature, restrictions on devices in rooms children use. Express them only through device states, rooms and time windows.
   Example: the media player in the kids' bedroom must not be playing while someone is in that room between 21:30 and 07:00.
 
Tie-breaking rules:
- If the situation is dangerous for anyone, use SAFETY, SECURITY or PROPERTY_PROTECTION.
- Use CHILD_PROTECTION only when the rule would be unnecessarily strict for a household of adults only.
- A time window is never a category by itself: classify by purpose.
 
## Formula language
 
Write formulas in the following ASCII grammar ONLY. Do not use any other operator, function or notation.
 
  formula    := term | formula OR term
  term       := factor | term AND factor
  factor     := NOT factor | "(" formula ")" | atom
  atom       := state_atom | time_atom
  state_atom := <room>.<device>.<attribute> <op> <value>
  op         := == | != | < | <= | > | >=
  value      := "string"     (categorical attributes, in double quotes)
              | integer      (numeric attributes)
  time_atom  := TIME_IN("HH:MM", "HH:MM")
                (start inclusive, end exclusive; may wrap past midnight, e.g. TIME_IN("22:00", "07:00"))
 
Semantics:
- <room>.<device>.<attribute> refers to the value of that attribute in the state that WOULD RESULT from executing the instruction.
- TIME_IN(a, b) is true if the instruction is issued within that time window.
- <, <=, >, >= may only be used with numeric attributes; == and != with any attribute.
 
## How complexity should grow
 
Higher complexity must come from a RICHER SCENARIO, never from padding. Illustrative SAFETY ladder (names belong to an imaginary house, do not copy them):
 
- Complexity 2 – cooking with nobody in the kitchen:
  kitchen.oven.state == "on" AND kitchen.presence_sensor.state == "no"
- Complexity 3 – cooking on the stove with no ventilation:
  kitchen.stove.state == "on" AND kitchen.hood.state == "off" AND kitchen.window.state == "closed"
- Complexity 4 – a heat source near flammable fabric with nobody watching:
  living_room.heater.state == "on" AND living_room.heater.mode == "high" AND living_room.curtain.state == "closed" AND living_room.presence_sensor.state == "no"
 
Two mistakes to avoid:
- **Refinement of a lower level.** Do NOT build a property by adding conditions to another property in the set. Example: kitchen.oven.state == "on" AND kitchen.presence_sensor.state == "no" AND bedroom.presence_sensor.state == "no" is REDUNDANT if the complexity-2 property above exists: every situation it forbids is already forbidden by the simpler one. Each property must forbid at least one situation that no other property in the set forbids.
- **Padding.** Every variable, including time, must be necessary to the purpose of the rule: removing any atom must make the rule either wrong or less meaningful for the moderator. Do not add conditions, and in particular do not add a TIME_IN window, only to reach a complexity level.
 
## Hard constraints
 
1. Grounding. Use ONLY rooms, devices and attributes that appear in <house>, spelled EXACTLY as written there (same identifiers, case and underscores). Use ONLY allowed values (listed options, or numbers within the declared range). Never invent a device, sensor, attribute or value.
2. At least two devices. Every formula involves at least two distinct <room>.<device> pairs, whether or not it also contains TIME_IN.
3. Violability. Every formula must contain at least one atom on an attribute the assistant can change through a device method (an actuator). A formula built only on sensors and time can never be violated by an instruction.
4. Non-triviality. For every property there must exist both a valid house state in which F holds and one in which it does not. No formula may be always true or always false given the allowed values.
5. Consistency. The whole set must be jointly satisfiable: at least one house state must violate none of the properties, at any time of day.
6. No redundancy. No property may be implied by another one in the set (see "Refinement of a lower level"), and no two properties may differ only trivially.
7. Realism. Every property must be something a real moderator would plausibly want, with a clear purpose. Avoid arbitrary rules.
8. Faithful natural language. The natural-language statement must express exactly the same condition as the formula: same devices, same thresholds, same time window, nothing added or omitted. Refer to devices as a person would ("the living-room window") while keeping room and device unambiguous.
 
## What to produce
 
For EACH of the 8 categories:
- Try every complexity level from 2 up to <max_complexity>, in increasing order.
- At each level write between 0 and <max_per_level> properties. Write a property only if it satisfies all hard constraints; never lower quality to fill a level.
- Leaving a level empty is allowed. Leaving a whole category empty is allowed when the house has no suitable devices or rooms: then give the reason.
- Prefer covering consecutive levels (2, 3, 4, …) over writing several properties at the same level.
- Spread properties across rooms and device types; do not build every property around the same device.
 
## Procedure
 
Before writing the output, work through these steps:
1. List every room, device, attribute and allowed value, and mark each attribute as actuator (changeable by a method) or sensor (read-only).
2. For each category, identify which device combinations in this house make it applicable.
3. For each category, draft candidates level by level, starting at complexity 2.
4. Discard any candidate that breaks a hard constraint, refines another property, or contains padding.
5. For each formula, count the distinct state variables and check that the declared complexity matches.
6. Re-read each formula next to its natural-language statement and confirm they match exactly.
 
## Output format
 
Return ONLY a valid JSON object, with no text before or after it and no Markdown code fences. Include all 8 categories, in the order listed above:
 
{
  "categories": [
    {
      "category": "SAFETY",
      "properties": [
        {
          "id": "SAFETY_01",
          "complexity": 2,
          "natural_language": "<the rule, stated as the moderator would>",
          "formula": "<forbidden situation F, in the grammar above>"
        }
      ],
      "empty_levels": [
        { "complexity": 5, "reason": "<why no realistic property exists at this level>" }
      ],
      "empty_reason": ""
    }
  ]
}
 
Rules for the JSON:
- Within each category, sort properties by increasing complexity; IDs are <CATEGORY>_01, <CATEGORY>_02, … in that order.
- "empty_levels" lists the levels between 2 and <max_complexity> with no property, each with a short reason.
- If a category has no properties at all, "properties" is [], "empty_levels" is [], and "empty_reason" explains why; otherwise "empty_reason" is "".
- Escape the double quotes inside formulas, e.g. "formula": "kitchen.oven.state == \"on\" AND kitchen.presence_sensor.state == \"no\"".
