import z3
from .base import Protocol, Transition


class LockServer(Protocol):
    name = 'lock_server'

    def __init__(self):
        client, server = z3.DeclareSort('Client'), z3.DeclareSort('Server')
        self.sorts = {'Client': client, 'Server': server}
        self.relations = {
            'link': (['Client', 'Server'], z3.Function('link', client, server, z3.BoolSort()), z3.Function('link_post', client, server, z3.BoolSort())),
            'semaphore': (['Server'], z3.Function('semaphore', server, z3.BoolSort()), z3.Function('semaphore_post', server, z3.BoolSort())),
        }

    def init(self):
        c = z3.Const('C', self.sorts['Client'])
        s = z3.Const('S', self.sorts['Server'])
        _, link, _ = self.relations['link']
        _, sem, _ = self.relations['semaphore']
        return z3.And(z3.ForAll([s], sem(s)), z3.ForAll([c, s], z3.Not(link(c, s))))

    def transitions(self):
        client, server = self.sorts['Client'], self.sorts['Server']
        c, C = z3.Consts('c C', client)
        s, S = z3.Consts('s S', server)
        _, link, lp = self.relations['link']
        _, sem, sp = self.relations['semaphore']
        selected = z3.And(C == c, S == s)
        params = [('c', client), ('s', server)]
        return [
            Transition('connect', params.copy(), z3.And(sem(s),
                z3.ForAll([C, S], lp(C, S) == z3.Or(link(C, S), selected)),
                z3.ForAll([S], sp(S) == z3.And(sem(S), S != s)))),
            Transition('disconnect', params.copy(), z3.And(link(c, s),
                z3.ForAll([C, S], lp(C, S) == z3.And(link(C, S), z3.Not(selected))),
                z3.ForAll([S], sp(S) == z3.Or(sem(S), S == s)))),
        ]

    def safety(self):
        return 'forall C1:Client, C2:Client, S:Server. (link(C1, S) and link(C2, S)) => C1 == C2'

    def ground_truth_invariants(self):
        return ['forall C:Client, S:Server. link(C, S) => not semaphore(S)']

    def description_for_llm(self):
        return '''Sorts: Client, Server (nonempty uninterpreted domains).
Relations: link(Client, Server), semaphore(Server).
Initially every semaphore is true and every link is false.
connect(c,s): requires semaphore(s); adds link(c,s), clears semaphore(s).
disconnect(c,s): requires link(c,s); removes link(c,s), sets semaphore(s).
All other tuples remain unchanged.
Safety: ''' + self.safety()
