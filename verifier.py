import sys
import re

# Lexical token definitions (regexes)
TOKEN_TYPES = [
    ('WS', r'[ \t\r\n]+'),
    ('COMMENT', r'(?s:/\*.*?\*/)|//[^\n]*'),
    ('STRING', r'"[^"]*"'),
    ('VAR', r'\bvar\b'),
    ('SUB', r'\bsub\b'),
    ('IF', r'\bif\b'),
    ('ELSE', r'\belse\b'),
    ('WHILE', r'\bwhile\b'),
    ('CALL', r'\bcall\b'),
    ('ON_ERROR', r'on_error:'),
    ('HALT', r'\bHALT\b'),
    ('RAISE', r'\bRAISE\b'),
    ('RETRY', r'RETRY\(max=[0-9]+\)'),
    ('INPUT', r'input:'),
    ('OUTPUT', r'output:'),
    ('ARROW', r'->'),
    ('LPAREN', r'\('),
    ('RPAREN', r'\)'),
    ('LBRACE', r'\{'),
    ('RBRACE', r'\}'),
    ('COMMA', r','),
    ('EQUALS', r'='),
    ('IDENTIFIER', r'[a-zA-Z_][a-zA-Z0-9_]*'),
    ('MISMATCH', r'.'), # Catch-all for syntax errors in lexer
]

class Lexer:
    def __init__(self, text):
        self.text = text
        self.tokens = []
        self.tokenize()

    def tokenize(self):
        token_regex = '|'.join('(?P<%s>%s)' % pair for pair in TOKEN_TYPES)
        line_num = 1
        for match in re.finditer(token_regex, self.text):
            tok_type = match.lastgroup
            value = match.group(tok_type)
            
            if tok_type == 'MISMATCH':
                raise SyntaxError(f"Unexpected character {value!r} on line {line_num}")
            elif tok_type == 'WS' or tok_type == 'COMMENT':
                # Track line numbers for accurate error reporting
                line_num += value.count('\n')
                continue
                
            self.tokens.append((tok_type, value, line_num))
        self.tokens.append(('EOF', '', line_num))

class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def current(self):
        return self.tokens[self.pos]

    def consume(self, expected_type):
        if self.current()[0] == expected_type:
            val = self.current()[1]
            self.pos += 1
            return val
        else:
            tok = self.current()
            raise SyntaxError(f"Line {tok[2]}: Expected {expected_type}, got {tok[0]} ('{tok[1]}')")

    def peek(self, expected_type):
        return self.current()[0] == expected_type

    def parse_program(self):
        while not self.peek('EOF'):
            self.parse_statement()
        self.consume('EOF')

    def parse_statement(self):
        if self.peek('CALL'):
            self.parse_call_stmt()
        elif self.peek('IF'):
            self.parse_if_stmt()
        elif self.peek('WHILE'):
            self.parse_while_stmt()
        elif self.peek('SUB'):
            self.parse_sub_def()
        elif self.peek('VAR'):
            self.parse_var_decl()
        elif self.peek('ON_ERROR'):
            self.parse_error_stmt()
        else:
            tok = self.current()
            raise SyntaxError(f"Line {tok[2]}: Unexpected statement token: {tok[0]} ('{tok[1]}'). Expected one of (call, if, while, sub, var, on_error: )")

    def parse_call_stmt(self):
        self.consume('CALL')
        self.consume('IDENTIFIER')
        self.consume('LPAREN')
        self.parse_input_list()
        self.consume('RPAREN')
        # Standard call mapping directly binds -> output:
        # Note: If no arrow, it matches condition_call structure!
        # The parser grammar implies 'call_stmt' MUST have an arrow and output. 
        # Inside top-level statements, ADSL requires output assignment.
        if self.peek('ARROW'):
            self.consume('ARROW')
            self.consume('OUTPUT')
            self.parse_file_list()
        else:
            # We strictly enforce `-> output:` for root-level calls per ADSL spec 
            # condition_calls shouldn't be valid as standalone statements
            tok = self.current()
            raise SyntaxError(f"Line {tok[2]}: Expected '-> output:' for call statement, missing output binding.")

    def parse_condition_call(self):
        self.consume('CALL')
        self.consume('IDENTIFIER')
        self.consume('LPAREN')
        self.parse_input_list()
        self.consume('RPAREN')
        # condition call does NOT have an output binding
        if self.peek('ARROW'):
            tok = self.current()
            raise SyntaxError(f"Line {tok[2]}: Condition checks should not have output bindings ('->')")

    def parse_if_stmt(self):
        self.consume('IF')
        self.parse_condition_call()
        self.consume('LBRACE')
        while not self.peek('RBRACE') and not self.peek('EOF'):
            self.parse_statement()
        self.consume('RBRACE')
        if self.peek('ELSE'):
            self.consume('ELSE')
            self.consume('LBRACE')
            while not self.peek('RBRACE') and not self.peek('EOF'):
                self.parse_statement()
            self.consume('RBRACE')

    def parse_while_stmt(self):
        self.consume('WHILE')
        self.parse_condition_call()
        self.consume('LBRACE')
        while not self.peek('RBRACE') and not self.peek('EOF'):
            self.parse_statement()
        self.consume('RBRACE')

    def parse_sub_def(self):
        self.consume('SUB')
        self.consume('IDENTIFIER')
        self.consume('LPAREN')
        self.parse_input_list()
        self.consume('RPAREN')
        self.consume('ARROW')
        self.parse_file_list()
        self.consume('LBRACE')
        while not self.peek('RBRACE') and not self.peek('EOF'):
            self.parse_statement()
        self.consume('RBRACE')

    def parse_var_decl(self):
        self.consume('VAR')
        self.consume('IDENTIFIER')
        self.consume('EQUALS')
        self.consume('STRING')

    def parse_error_stmt(self):
        self.consume('ON_ERROR')
        if self.peek('HALT'):
            self.consume('HALT')
        elif self.peek('RAISE'):
            self.consume('RAISE')
        elif self.peek('RETRY'):
            self.consume('RETRY')
        else:
            tok = self.current()
            raise SyntaxError(f"Line {tok[2]}: Expected HALT, RAISE, or RETRY, got {tok[0]} ('{tok[1]}')")

    def parse_input_list(self):
        if self.peek('INPUT'):
            self.consume('INPUT')
            
        self.parse_file_ref()
        while self.peek('COMMA'):
            self.consume('COMMA')
            self.parse_file_ref()

    def parse_file_list(self):
        self.parse_file_ref()
        while self.peek('COMMA'):
            self.consume('COMMA')
            self.parse_file_ref()

    def parse_file_ref(self):
        if self.peek('STRING'):
            self.consume('STRING')
        elif self.peek('IDENTIFIER'):
            self.consume('IDENTIFIER')
        else:
            tok = self.current()
            raise SyntaxError(f"Line {tok[2]}: Expected string literal or variable identifier, got {tok[0]} ('{tok[1]}')")

def verify(filepath):
    """Reads a file and validates it against the ADSL EBNF grammar."""
    with open(filepath, 'r') as f:
        text = f.read()
    
    try:
        lexer = Lexer(text)
        parser = Parser(lexer.tokens)
        parser.parse_program()
        print(f"Success: '{filepath}' conforms perfectly to the ADSL specification.")
        return True
    except SyntaxError as e:
        print(f"Syntax Error in '{filepath}':\n  {e}")
        return False
    except FileNotFoundError:
        print(f"Error: File '{filepath}' not found.")
        return False
    except Exception as e:
        print(f"Unexpected parsing error on '{filepath}': {e}")
        return False

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"ADSL Linter/Verifier (v0.1)\nUsage: python verifier.py <file.al>")
        sys.exit(1)
    
    success = True
    for file in sys.argv[1:]:
        if not verify(file):
            success = False
            
    sys.exit(0 if success else 1)
